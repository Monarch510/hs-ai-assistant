"""工作单待补牌：跟随证据按空效果占位，别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class FollowTheEvidenceTest(unittest.TestCase):
    def test_real_card(self) -> None:
        db = cards.load()
        card = db.get("CAP_402")
        if card is None:
            self.skipTest("卡库里没有 CAP_402")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_synthetic(self) -> None:
        card = Card("T_FOLLOW", "跟随证据", 1, "WARLOCK", "SPELL",
                    text="将一张3/3的卧底小鬼置入敌方牌库。")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse(self) -> None:
        card = Card("T_FOLLOW2", "跟随证据", 1, "WARLOCK", "SPELL",
                    text="将一张3/3的随从置入你的牌库。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
