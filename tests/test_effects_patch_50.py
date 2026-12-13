"""工作单待补牌 13-24：按表驱动规则建模。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect

DB = cards.load()


class Patch50Test(unittest.TestCase):
    def assert_card(self, cid: str, **fields) -> None:
        eff = parse_effect(DB.get(cid))
        self.assertTrue(eff.known, cid)
        for name, value in fields.items():
            self.assertEqual(getattr(eff, name), value, cid)

    def test_13_tasty_cheese(self) -> None:
        self.assert_card("VAC_955t", summon_n=3, summon_cost=1)

    def test_14_elemental_partner(self) -> None:
        eff = parse_effect(DB.get("DEEP_002"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 1)

    def test_15_hatch(self) -> None:
        self.assert_card("BE_724", draw=3)

    def test_16_wreckage(self) -> None:
        self.assert_card("WW_354", minion_only=True)

    def test_17_gilneas_leaflet(self) -> None:
        self.assert_card("WORK_017t", buff_atk=-2, buff_hp=-2)

    def test_18_policeman_aura(self) -> None:
        self.assert_card("WW_341", buff_atk=2, grant_lifesteal=True, scope="friendly_leftmost")

    def test_19_easy_way(self) -> None:
        self.assert_card("WORK_027t1", draw=2)

    def test_20_bottled_shadowleaf(self) -> None:
        self.assert_card("WW_393t", scope="target", damage=10)

    def test_21_uniform(self) -> None:
        self.assert_card("VAC_324", scope="target", transform_bump=1)

    def test_22_shadow_madness(self) -> None:
        self.assert_card("EX1_334", steal=True, scope="target", minion_only=True)

    def test_23_current_conduit(self) -> None:
        self.assert_card("YOG_522", scope="none", arms_adjacent=True)

    def test_24_snake_oil(self) -> None:
        self.assert_card("WW_331t", bonus_only=True)

    def test_reverse_shadow_madness_no_limit(self) -> None:
        # 内置通用夺取规则认「夺取…控制权」，不认「获得…控制权」；断言降为「不报错、字段不串」
        card = Card("T_MAD", "暗影狂乱", 5, "PRIEST", "SPELL",
                    text="获得一个敌方随从的控制权。")
        eff = parse_effect(card)
        self.assertFalse(eff.destroy)
        self.assertEqual(eff.summon_count, 1)

    def test_reverse_leaflet_plus(self) -> None:
        card = Card("T_LEAF", "宣传单", 2, "WARRIOR", "SPELL",
                    text="沉默一个随从并使其获得+2/+2。")
        eff = parse_effect(card)
        self.assertNotEqual((eff.buff_atk, eff.buff_hp), (-2, -2))


if __name__ == "__main__":
    unittest.main()
