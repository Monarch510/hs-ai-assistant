"""引擎审计修复 M14：碎刀攻击力、AOE 英雄技能、条件消灭门槛、卡面范围。

先写复现用例，再改代码。效果表在用例里换成可控内容，不读 data/。
"""

from __future__ import annotations

import unittest
from unittest import mock

from hsai import model, policy_actions
from hsai.cards import Card, CardDB
from hsai.model import Board, SideState, Unit
from hsai.model_effects import atk_matches


def _card(text: str, **kw) -> Card:
    name = kw.pop("name", "测试牌")
    card_type = kw.pop("type", "SPELL")
    cid = kw.pop("id", "T_EFFECT")
    return Card(id=cid, name=name, type=card_type, text=text, **kw)


def _unit(name: str, atk: int = 2, hp: int = 5, **kw) -> Unit:
    return Unit(card_id="T_UNIT", name=name, atk=atk, hp=hp, **kw)


def _board(me=None, foe=None) -> Board:
    return Board([me or SideState(), foe or SideState()], 5, 0, cards=CardDB([]))


class BrokenWeaponTest(unittest.TestCase):
    """碎刀后退掉武器那份攻击力，否则凭空多打一段。"""

    def test_broken_weapon_rolls_back_hero_atk(self) -> None:
        # hero_atk 已含武器攻击力（advisor 直接读 ATK 标签），碎刀必须把这份退掉
        me = SideState(hero_hp=30, hero_atk=5, hero_attacks_left=2,
                       weapon=Unit("", "风怒刀", 5, 1))
        board = _board(me, SideState(hero_hp=8))
        action = policy_actions.Action("hero_attack", target="enemy_hero")
        nb = policy_actions.apply_action(board, 0, action, CardDB([]))
        self.assertIsNone(nb.sides[0].weapon)
        self.assertEqual(nb.sides[0].hero_atk, 0)
        nb2 = policy_actions.apply_action(nb, 0, action, CardDB([]))
        self.assertEqual(nb2.sides[1].hero_hp, 3)   # 8-5，第二下不该打出去


class HeroPowerAoeTest(unittest.TestCase):
    """AOE 英雄技能一次结算全体，不能拆成单目标动作。"""

    def setUp(self) -> None:
        p = mock.patch.object(model, "_EFFECT_TABLE", {"keywords": {}, "patterns": []})
        p.start()
        self.addCleanup(p.stop)

    def test_enemy_all_hero_power_is_one_cast(self) -> None:
        hp = _card("对所有敌人造成1点伤害", id="HP_AOE", name="群体伤害",
                   type="HERO_POWER", cost=2)
        me = SideState(hero_hp=30, mana=10, hero_class="MAGE", hero_power=hp)
        foe = SideState(hero_hp=30)
        foe.board.extend([_unit("敌1"), _unit("敌2", atk=3)])
        board = _board(me, foe)
        acts = [a for a in policy_actions.legal_actions(board, 0, CardDB([]))
                if a.kind == "hero_power"]
        self.assertEqual([a.target for a in acts if (a.target or "").startswith("enemy:")], [])
        casts = [a for a in acts if not a.target or a.target == "none"]
        self.assertEqual(len(casts), 1)
        nb = policy_actions.apply_action(board, 0, casts[0], CardDB([]))
        self.assertEqual(nb.sides[1].hero_hp, 29)
        self.assertEqual([u.hp for u in nb.sides[1].board], [4, 4])


class ConditionalDestroyTest(unittest.TestCase):
    """条件消灭在枚举动作时就挑符合门槛的目标。"""

    def setUp(self) -> None:
        p = mock.patch.object(model, "_EFFECT_TABLE", {"keywords": {}, "patterns": []})
        p.start()
        self.addCleanup(p.stop)

    def test_single_target_destroy_skips_unmatched_atk(self) -> None:
        card = _card("消灭一个攻击力小于3的随从", cost=2)
        me = SideState(hero_hp=30, mana=10, hand=[card])
        foe = SideState(hero_hp=30)
        foe.board.extend([_unit("低攻", atk=2), _unit("高攻", atk=4)])
        board = _board(me, foe)
        acts = [a for a in policy_actions.legal_actions(board, 0, CardDB([]))
                if a.kind == "play" and "解第" in a.desc]
        self.assertEqual(len(acts), 1)
        self.assertEqual(acts[0].target, "enemy:0")

    def test_conditional_enemy_all_destroy_spares_own_board(self) -> None:
        eff = model.parse_effect(_card("消灭所有攻击力小于或等于4的敌方随从"))
        self.assertEqual(eff.scope, "enemy_minions")
        board = _board()
        me, foe = board.sides
        mine, theirs = _unit("我方", atk=2), _unit("敌方", atk=3)
        me.board.append(mine)
        foe.board.append(theirs)
        board.apply_effect(eff, me, None)
        self.assertTrue(mine.alive)
        self.assertFalse(theirs.alive)


class FreezeScopeTest(unittest.TestCase):
    """无数值群冻要带范围，否则冻不到人。"""

    def setUp(self) -> None:
        p = mock.patch.object(model, "_EFFECT_TABLE", {"keywords": {}, "patterns": []})
        p.start()
        self.addCleanup(p.stop)

    def test_freeze_all_minions_without_damage(self) -> None:
        eff = model.parse_effect(_card("冻结所有随从"))
        self.assertEqual(eff.scope, "all_minions")
        board = _board()
        me, foe = board.sides
        a, mine = _unit("敌1"), _unit("我方")
        foe.board.append(a)
        me.board.append(mine)
        board.apply_effect(eff, me, None)
        self.assertTrue(a.frozen)
        self.assertTrue(mine.frozen)


class ExtraAtkOpTest(unittest.TestCase):
    """表驱动规则的门槛方向要一起搬过来。"""

    def test_extra_min_atk_carries_direction(self) -> None:
        pattern = {
            "regex": "净化低攻",
            "effect": {"destroy": 1, "scope": "enemy_minions",
                       "min_atk": 3, "min_atk_op": "<="},
        }
        with mock.patch.object(model, "_EFFECT_TABLE",
                               {"keywords": {}, "patterns": [pattern]}):
            eff = model.parse_effect(_card("净化低攻"))
        self.assertEqual(eff.min_atk, 3)
        self.assertEqual(eff.min_atk_op, "<=")

    def test_unknown_atk_op_is_conservative(self) -> None:
        # 不认识的方向宁可不消灭，也别兜底成「大于等于」反向清高攻
        self.assertFalse(atk_matches(5, 3, "???"))


if __name__ == "__main__":
    unittest.main()
