"""黏弹：给对手的负面法术，相邻手牌加费；Effect 无字段，按空效果占位。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model_effects import parse_effect


class StickyGlueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_real_card(self) -> None:
        card = self.db.get("CATA_186t")
        if card is None:
            self.skipTest("卡库里没有 CATA_186t")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_synthetic_card(self) -> None:
        card = Card("T_STICKY", "黏弹", 2, "NEUTRAL", "SPELL",
                    text="手牌中相邻卡牌的法力值消耗增加（1）点。")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_decrease_cost_not_matched(self) -> None:
        card = Card("T_OTHER", "别的牌", 2, "NEUTRAL", "SPELL",
                    text="手牌中相邻卡牌的法力值消耗减少（1）点。")
        self.assertNotEqual(parse_effect(card).scope, "none")


if __name__ == "__main__":
    unittest.main()
