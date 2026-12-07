"""梦境行者：卡面只有「冲锋」，整句锚点占位，不误伤带冲锋的卡。"""

import unittest

from hsai import cards
from hsai.model_effects import parse_effect


class ChargePlaceholderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_dreamwalker(self) -> None:
        card = self.db.get("EDR_100t6")
        if card is None:
            self.skipTest("卡库里没有 EDR_100t6")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_exact_charge_text(self) -> None:
        eff = parse_effect(cards.Card("T_CHARGE", "冲锋法术", 0, "NEUTRAL", "SPELL", text="冲锋"))
        self.assertEqual(eff.scope, "none")

    def test_charge_with_other_text_not_matched(self) -> None:
        eff = parse_effect(cards.Card("T_CHARGE2", "冲锋随从", 3, "NEUTRAL", "MINION",
                                      text="冲锋。战吼：抽一张牌。"))
        self.assertNotEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
