"""工作单待补牌：新月仪式与三张适配选项别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class Patch42Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_new_moon_ritual(self) -> None:
        eff = parse_effect(self.db.get("EDR_461"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_n, 2)
        self.assertEqual(eff.summon_cost, 3)

    def test_windfury_adaptation(self) -> None:
        eff = parse_effect(self.db.get("UNG_999t7"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_divine_shield_adaptation(self) -> None:
        eff = parse_effect(self.db.get("UNG_999t8"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_elusive_adaptation(self) -> None:
        eff = parse_effect(self.db.get("UNG_999t5"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_windfury_with_draw(self) -> None:
        card = Card("SYN_FURY", "测试", 2, "NEUTRAL", "SPELL",
                    text="风怒。抽一张牌。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
