"""工作单待补牌 1-12：按表驱动规则建模。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect

DB = cards.load()


class Patch49Test(unittest.TestCase):
    def assert_card(self, cid: str, **fields) -> None:
        eff = parse_effect(DB.get(cid))
        self.assertTrue(eff.known, cid)
        for name, value in fields.items():
            self.assertEqual(getattr(eff, name), value, cid)

    def test_01_endless_trial(self) -> None:
        self.assert_card("CAP_405tb3", scope="none")

    def test_02_food_chain(self) -> None:
        self.assert_card("TLC_830", scope="none")

    def test_03_joyride(self) -> None:
        self.assert_card("WW_053", draw=1)

    def test_04_holy_libation(self) -> None:
        self.assert_card("VAC_916", divine_shield=True)

    def test_05_misdirect(self) -> None:
        self.assert_card("WW_348", random_damages=(3, 2, 1))

    def test_06_bottled_wisp(self) -> None:
        self.assert_card("WW_052t2", summon_atk=1, summon_hp=1, summon_count=1)

    def test_07_mayhem(self) -> None:
        self.assert_card("CAP_405t1", scope="none")

    def test_08_wish_come_true(self) -> None:
        eff = parse_effect(DB.get("TIME_616"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 1)

    def test_09_suitcase(self) -> None:
        self.assert_card("VAC_935t", draw=2)

    def test_10_grand_feast(self) -> None:
        self.assert_card("VAC_528", draw=3)

    def test_11_starlight_summon(self) -> None:
        eff = parse_effect(DB.get("BE_252"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 1)

    def test_12_unstable_portal(self) -> None:
        self.assert_card("TIME_000", draw=1)

    def test_reverse_two_card_feast(self) -> None:
        card = Card("T_FEAST2", "抽取两张", 3, "WARLOCK", "SPELL",
                    text="抽取两张不同类型的随从牌。")
        self.assertNotEqual(parse_effect(card).draw, 3)


if __name__ == "__main__":
    unittest.main()
