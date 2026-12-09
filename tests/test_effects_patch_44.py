"""工作单待补牌：梦境（弹回手牌）按空效果占位，别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class DreamTest(unittest.TestCase):
    def test_dream(self) -> None:
        eff = parse_effect(cards.load().get("DREAM_04"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_bounce_all(self) -> None:
        card = Card("T_BOUNCE_ALL", "全体弹回", 4, "NEUTRAL", "SPELL",
                    text="将所有随从移回其拥有者的手牌。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
