"""待补牌第二批（6-7）：误炸随机分段 / 警务光环最左随从。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import Board, SideState, Unit, parse_effect
from hsai.policy_actions import Action, apply_action

DB = cards.load()


class Patch52Test(unittest.TestCase):
    def test_06_misdirect_random_damages(self) -> None:
        eff = parse_effect(DB.get("WW_348"))
        self.assertEqual(eff.random_damages, (3, 2, 1))
        self.assertEqual(eff.scope, "random_enemies")

        me = SideState(hero_hp=30, mana=10, hand=[DB.get("WW_348")])
        # 两个敌方随从，三段依次 3→2→1，第一只吃到前两段共 5
        foe = SideState(hero_hp=30, board=[Unit("", "甲", 1, 10), Unit("", "乙", 1, 10)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0), DB)
        total = sum(10 - u.hp for u in nb.sides[1].board)
        self.assertEqual(total, 6)
        # 三段依次 3+2+1=6 总伤；落点由实体创建顺序决定，只断言总量
        self.assertEqual(sum(10 - u.hp for u in nb.sides[1].board), 6)

    def test_06_quickdraw_hits_single_target(self) -> None:
        c = DB.get("WW_348")
        c2 = Card(c.id, c.name, c.cost, c.card_class, c.type, text=c.text,
                  drawn_this_turn=True)
        eff = parse_effect(c2)
        self.assertEqual(eff.damage, 6)
        self.assertEqual(eff.random_damages, ())
        self.assertEqual(eff.scope, "target")
        me = SideState(hero_hp=30, mana=10, hand=[c2])
        foe = SideState(hero_hp=30, board=[Unit("", "靶子", 1, 10)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        self.assertEqual(nb.sides[1].board[0].hp, 4)

    def test_06_reverse_other_damage_not_split(self) -> None:
        eff = parse_effect(Card("T_DMG", "直伤", 2, "PRIEST", "SPELL",
                                text="造成3点伤害。"))
        self.assertEqual(eff.random_damages, ())
        self.assertEqual(eff.damage, 3)

    def test_07_police_aura(self) -> None:
        eff = parse_effect(DB.get("WW_341"))
        self.assertEqual(eff.scope, "friendly_leftmost")
        self.assertEqual(eff.buff_atk, 2)
        self.assertTrue(eff.grant_lifesteal)

        me = SideState(hero_hp=30, mana=10, hand=[DB.get("WW_341")],
                       board=[Unit("", "左", 1, 5), Unit("", "右", 2, 3)])
        b = Board([me, SideState(hero_hp=30)], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0), DB)
        left, right = nb.sides[0].board
        self.assertEqual(left.atk, 3)
        self.assertTrue(left.lifesteal)
        self.assertEqual(right.atk, 2)
        self.assertFalse(right.lifesteal)

    def test_07_reverse_no_leftmost_rule(self) -> None:
        eff = parse_effect(Card("T aura", "假光环", 3, "PALADIN", "SPELL",
                                text="你的随从获得+2攻击力。"))
        self.assertFalse(eff.grant_lifesteal)
        self.assertNotEqual(eff.scope, "friendly_leftmost")


if __name__ == "__main__":
    unittest.main()
