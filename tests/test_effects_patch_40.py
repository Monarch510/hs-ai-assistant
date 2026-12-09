"""工作单待补牌：能量仪式按抽 2 张近似，别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.model import parse_effect


class EnergyRitualTest(unittest.TestCase):
    def test_energy_ritual_parses(self) -> None:
        db = cards.load()
        card = db.by_name["能量仪式"]
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.draw, 2)

    def test_energy_ritual_not_empty(self) -> None:
        db = cards.load()
        card = db.by_name["能量仪式"]
        eff = parse_effect(card)
        self.assertFalse(eff.is_empty())


if __name__ == "__main__":
    unittest.main()
