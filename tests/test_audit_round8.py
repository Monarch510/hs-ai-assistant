"""第八轮审计回归：英雄技能打脸口径、战吼翻倍闸门、攻击力文本、英雄 0 血。

这些口径错了不报错，只是「打不到脸却报能斩杀」「该翻倍的战吼只结算一次」。
每组都用可复现的最小局面把行为钉住。
"""

from __future__ import annotations

import unittest

from hsai import cards, policy
from hsai.cards import Card, CardDB
from hsai.model import Board, SideState, Unit, parse_effect

REAL: CardDB = cards.load()


def _board(me: SideState, foe: SideState, db: CardDB = REAL) -> Board:
    return Board([me, foe], turn=9, active=0, cards=db)


class HeroPowerFaceTest(unittest.TestCase):
    """英雄技能能否打脸要和法术池同口径，不能只要有伤害就算。"""

    def test_minion_only_hero_power_not_counted_as_face(self) -> None:
        hp = Card(id="HP_R8_MINION", name="群体打击", cost=2, type="HERO_POWER",
                  text="对所有敌方随从造成3点伤害")
        me = SideState(hero_hp=30, mana=10, max_mana=10, hero_class="SHAMAN", hero_power=hp)
        foe = SideState(hero_hp=3)
        r = policy.max_face_damage(_board(me, foe), 0, REAL)
        self.assertEqual(r["hero_power"], 0, "只能打随从的技能不该算进斩杀")
        self.assertFalse(r["lethal"])

    def test_face_hero_power_still_counted(self) -> None:
        hp = Card(id="HP_R8_FACE", name="稳固射击", cost=2, type="HERO_POWER",
                  text="对敌方英雄造成2点伤害")
        me = SideState(hero_hp=30, mana=10, max_mana=10, hero_class="HUNTER", hero_power=hp)
        foe = SideState(hero_hp=2)
        r = policy.max_face_damage(_board(me, foe), 0, REAL)
        self.assertEqual(r["hero_power"], 2)
        self.assertTrue(r["lethal"])


class BattlecryDoubleTest(unittest.TestCase):
    """翻倍战吼要对所有已建模效果生效，别只认 damage/buff/heal/draw。"""

    def test_battlecry_mana_gain_is_settled_and_doubled(self) -> None:
        card = REAL.get("AT_038")        # 达纳苏斯豹骑士：战吼获得一个空法力水晶
        self.assertIsNotNone(card)
        eff = parse_effect(card)
        self.assertEqual(eff.mana, 1)
        me = SideState(hero_hp=30, mana=10, max_mana=10, minions_played=0,
                       hand=[card],
                       passive_rule={"count": "minion", "every": 1,
                                     "effect": "battlecry_double"})
        b = _board(me, SideState(hero_hp=30))
        nb = policy.apply_action(b, 0, policy.Action("play", card_idx=0), REAL)
        # 起手 10 - 卡牌费用 + 翻倍两次各回 1 费
        self.assertEqual(nb.sides[0].mana, me.mana - card.cost + 2)


class AttackTextTest(unittest.TestCase):
    """卡面攻击力文本要能被建模，别大量落到「效果未能建模」。"""

    def test_minion_attack_text_recognized(self) -> None:
        card = REAL.get("AT_074")     # 英勇圣印：使一个随从获得+3攻击力和圣盾
        self.assertIsNotNone(card)
        eff = parse_effect(card)
        self.assertEqual(eff.buff_atk, 3)
        self.assertTrue(eff.known)

    def test_hero_attack_text_recognized(self) -> None:
        card = REAL.get("BAR_891")    # 怒火（等级1）：使你的英雄获得+2攻击力
        self.assertIsNotNone(card)
        eff = parse_effect(card)
        self.assertEqual(eff.hero_atk_bonus, 2)
        self.assertTrue(eff.known)

    def test_hero_attack_is_settled(self) -> None:
        card = REAL.get("BAR_891t2")  # 怒火（等级3）：英雄获得+4攻击力
        self.assertIsNotNone(card)
        me = SideState(hero_hp=30, mana=10, max_mana=10, hero_atk=0,
                       hero_class="WARRIOR", hand=[card])
        b = _board(me, SideState(hero_hp=30))
        nb = policy.apply_action(b, 0, policy.Action("play", card_idx=0), REAL)
        self.assertEqual(nb.sides[0].hero_atk, 4)


class ZeroHeroHealthTest(unittest.TestCase):
    """英雄 HEALTH 标签为 0 是合法值，别被 `or 30` 当成「没读到」。"""

    def test_zero_health_is_not_replaced_by_default(self) -> None:
        from hsai.state import GameState
        from hsai.state_types import Entity, Side, T_DAMAGE, T_HEALTH

        st = GameState.__new__(GameState)   # 只测纯函数 _hero_stats，不建整局
        st.cards = None
        hero = Entity(1, card_id="HERO_01")
        hero.tags[T_HEALTH] = 0
        hero.tags[T_DAMAGE] = 0
        side = Side(player_id=1)
        st._class_from_hero_power = lambda _h: None
        st._hero_stats(side, hero)
        self.assertEqual(side.health, 0, "HEALTH=0 应被读成 0，而不是兜底 30")


if __name__ == "__main__":
    unittest.main()
