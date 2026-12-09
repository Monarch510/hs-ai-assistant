"""工作单待补牌：三张零费关键词牌别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class Patch43Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_bulkiness_adaptation(self) -> None:
        eff = parse_effect(self.db.get("UNG_999t6"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_misty_mist_adaptation(self) -> None:
        eff = parse_effect(self.db.get("UNG_999t10"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_corrupted_dream(self) -> None:
        eff = parse_effect(self.db.get("EDR_846t2"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_taunt_minion(self) -> None:
        card = Card("T_TAUNT_SENT", "嘲讽随从", 3, "NEUTRAL", "MINION",
                    text="嘲讽。战吼：抽一张牌。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
