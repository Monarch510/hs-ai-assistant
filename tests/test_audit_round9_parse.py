"""解析层审计修复 M2/M3/M4/S7/S10：先写复现用例，再改代码。

覆盖：条件消灭方向、敌方全体伤害、无伤害冻结范围、圣盾/剧毒直接消灭、发现闸。
不读 data/：效果表在用例里换成空表，只用内置文本规则。
"""

from __future__ import annotations

import unittest
from unittest import mock

from hsai.cards import Card
from hsai import model
from hsai import policy_actions
from hsai.model import Board, Effect, SideState, Unit


def _card(text: str, **kw) -> Card:
    name = kw.pop("name", "测试牌")
    return Card(id="T_EFFECT", name=name, type=kw.pop("type", "SPELL"), text=text, **kw)


def _unit(name: str, atk: int = 2, hp: int = 5, **kw) -> Unit:
    return Unit(card_id="T_UNIT", name=name, atk=atk, hp=hp, **kw)


def _board(me=None, foe=None):
    a = me or SideState()
    b = foe or SideState()
    return Board([a, b], 5, 0, cards=None), a, b


class ParseApplyAuditTest(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(model, "_EFFECT_TABLE", {"keywords": {}, "patterns": []})
        patcher.start()
        self.addCleanup(patcher.stop)

    # ---------- M2 条件消灭 ----------
    def test_destroy_less_than_direction(self) -> None:
        """「小于3」应杀低攻、留高攻——与旧的「留低攻」正好相反。"""
        eff = model.parse_effect(_card("消灭所有攻击力小于3的随从"))
        self.assertEqual(eff.min_atk, 3)
        self.assertEqual(eff.min_atk_op, "<")
        board, me, foe = _board()
        low, high = _unit("低攻", 2), _unit("高攻", 4)
        foe.board.extend([low, high])
        board.apply_effect(eff, me, None)
        self.assertEqual([low.alive, high.alive], [False, True])

    def test_destroy_greater_equal_direction(self) -> None:
        """「大于或等于5」应杀高攻、留低攻。"""
        eff = model.parse_effect(_card("消灭所有攻击力大于或等于5的随从"))
        self.assertEqual(eff.min_atk, 5)
        self.assertEqual(eff.min_atk_op, ">=")
        board, me, foe = _board()
        low, high = _unit("低攻", 4), _unit("高攻", 5)
        foe.board.extend([low, high])
        board.apply_effect(eff, me, None)
        self.assertEqual([low.alive, high.alive], [True, False])

    def test_destroy_one_with_condition(self) -> None:
        """单目标条件消灭：解第1个低攻随从，不能解第2个高攻随从。"""
        eff = model.parse_effect(_card("消灭一个攻击力小于3的随从"))
        self.assertTrue(eff.destroy)
        self.assertEqual(eff.min_atk_op, "<")
        self.assertEqual(eff.scope, "target")
        board, me, foe = _board()
        low, high = _unit("低攻", 2), _unit("高攻", 4)
        foe.board.extend([low, high])
        # 模拟按目标打：apply_effect 会对 target 校验门槛
        board.apply_effect(eff, me, high)
        self.assertTrue(high.alive)
        board.apply_effect(eff, me, low)
        self.assertFalse(low.alive)

    def test_destroy_all_enemy_minions_only(self) -> None:
        """「消灭所有敌方随从」只清对面，不动我方。"""
        eff = model.parse_effect(_card("消灭所有敌方随从"))
        self.assertEqual(eff.scope, "enemy_minions")
        board, me, foe = _board()
        mine, theirs = _unit("我方"), _unit("敌方")
        me.board.append(mine)
        foe.board.append(theirs)
        board.apply_effect(eff, me, None)
        self.assertTrue(mine.alive)
        self.assertFalse(theirs.alive)

    # ---------- M3 敌方全体伤害 ----------
    def test_enemy_all_damage_hits_minions_and_hero(self) -> None:
        """「对所有敌人造成N点伤害」随从和英雄都吃。"""
        eff = model.parse_effect(_card("对所有敌人造成2点伤害"))
        self.assertEqual(eff.scope, "enemy_all")
        self.assertTrue(model.can_hit_face(eff))
        board, me, foe = _board()
        a = _unit("敌1")
        foe.board.append(a)
        board.apply_effect(eff, me, None)
        self.assertEqual(a.hp, 3)
        self.assertEqual(foe.hero_hp, 28)

    # ---------- M4 无伤害冻结范围 ----------
    def test_freeze_all_enemy_minions_without_damage(self) -> None:
        """「冻结所有敌方随从」没有伤害，也要冻住对面全场。"""
        eff = model.parse_effect(_card("冻结所有敌方随从"))
        self.assertEqual(eff.damage, 0)
        self.assertEqual(eff.scope, "enemy_minions")
        board, me, foe = _board()
        a, b, mine = _unit("敌1"), _unit("敌2"), _unit("我方")
        foe.board.extend([a, b])
        me.board.append(mine)
        board.apply_effect(eff, me, None)
        self.assertTrue(a.frozen and b.frozen)
        self.assertFalse(mine.frozen)

    def test_freeze_all_enemy_includes_hero_face(self) -> None:
        """「冻结所有敌人」按 enemy_all 覆盖英雄（英雄不靠 frozen 字段生效，仅验 scope）。"""
        eff = model.parse_effect(_card("冻结所有敌人"))
        self.assertEqual(eff.scope, "enemy_all")

    # ---------- S7 圣盾/剧毒直接消灭 ----------
    def test_destroy_bypasses_divine_shield(self) -> None:
        """「消灭」是硬移除，圣盾挡不住。"""
        eff = model.parse_effect(_card("消灭一个随从"))
        board, me, foe = _board()
        victim = _unit("圣盾随从", divine=True)
        foe.board.append(victim)
        board.apply_effect(eff, me, victim)
        self.assertFalse(victim.alive)
        self.assertNotIn(victim, foe.board)

    def test_poisonous_attack_kills_divine_shield(self) -> None:
        """剧毒随从撞圣盾也直接消灭它。"""
        board, me, foe = _board()
        poison = _unit("剧毒", atk=1, poisonous=True)
        shield = _unit("圣盾", atk=5, divine=True)
        me.board.append(poison)
        foe.board.append(shield)
        action = policy_actions.Action(kind="attack", unit_idx=0, target="enemy:0")
        nb = policy_actions.apply_action(board, 0, action, None)
        # apply_action 在 clone 上结算：圣盾若只吃伤害会留在场上（divine 变 False），
        # 剧毒直接消灭才会从返回的 board 里移除
        self.assertEqual([u.name for u in nb.sides[1].board], [])

    # ---------- S10 发现闸门 ----------
    def test_discover_makes_effect_nonempty(self) -> None:
        """「发现一张牌」不该被战吼翻倍闸门当成空效果跳过。"""
        eff = model.parse_effect(_card("战吼：发现一张野兽牌"))
        self.assertEqual(eff.discover, 1)
        self.assertFalse(eff.is_empty())


if __name__ == "__main__":
    unittest.main()
