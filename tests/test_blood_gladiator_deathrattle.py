"""血斗士亡语从手牌召唤 +5/+5：按最贵的 7 费血斗士 12/12 近似。"""

from __future__ import annotations
import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect

DB = cards.load()


class BloodGladiatorDeathrattleTest(unittest.TestCase):
    def test_brothers_summon_fields(self) -> None:
        eff = parse_effect(DB.get("TIME_850t"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 1)
        self.assertEqual(eff.summon_atk, 12)
        self.assertEqual(eff.summon_hp, 12)
        self.assertEqual(eff.summon_costs, [7])

    def test_logosh_summon_fields(self) -> None:
        eff = parse_effect(DB.get("TIME_850"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 1)
        self.assertEqual(eff.summon_atk, 12)
        self.assertEqual(eff.summon_hp, 12)
        self.assertEqual(eff.summon_costs, [7])

    def test_reverse_generic_hand_summon_not_matched(self) -> None:
        eff = parse_effect(Card(
            "T_GENERIC_HAND", "假手牌召唤", 5, "NEUTRAL", "MINION",
            text="从你的手牌中召唤一位随从，使其获得+1/+1。"))
        self.assertNotEqual(eff.summon_atk, 12)
        self.assertNotEqual(eff.summon_costs, [7])


if __name__ == "__main__":
    unittest.main()
