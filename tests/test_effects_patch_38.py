"""21:07:49 局工作单：三张待补牌按空效果占位，别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.model import parse_effect


class EmptyPlaceholderRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _card(self, card_id: str):
        card = next((c for c in self.db.by_id.values() if c.id == card_id), None)
        if card is None:
            self.skipTest(f"卡库里没有 {card_id}")
        return card

    def test_time_707_parallel_reality(self) -> None:
        eff = parse_effect(self._card("TIME_707"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_fir_914_flame_power(self) -> None:
        eff = parse_effect(self._card("FIR_914"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_tlc_event_400_siege_gate(self) -> None:
        eff = parse_effect(self._card("TLC_EVENT_400"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
