"""工作单待补牌：野兽绊索/艰涩庭审/灵魂献祭，按表驱动规则建模。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class Patch46Test(unittest.TestCase):
    def test_beast_snare(self) -> None:
        eff = parse_effect(cards.load().get("JAIL_879"))
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_n, eff.summon_cost), (1, 5))

    def test_delayed_trial(self) -> None:
        eff = parse_effect(cards.load().get("CAP_405tb2"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_soul_sacrifice(self) -> None:
        eff = parse_effect(cards.load().get("JAIL_EVENT_101"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_two_beasts(self) -> None:
        card = Card("T_BEAST2", "召唤两只野兽", 4, "HUNTER", "SPELL",
                    text="随机召唤两只法力值消耗为（5）的野兽。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.summon_n, 1)


if __name__ == "__main__":
    unittest.main()
