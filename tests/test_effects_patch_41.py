"""工作单待补牌：野性印记/克苏恩仪式/墓晨虚空芽/水晶核心别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class Patch41Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_wild_might(self) -> None:
        eff = parse_effect(self.db.get("CORE_CS2_009"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.buff_atk, 2)
        self.assertEqual(eff.buff_hp, 3)
        self.assertEqual(eff.scope, "target")

    def test_c_thun_ritual(self) -> None:
        eff = parse_effect(self.db.get("BE_726"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_voidbloom_tender(self) -> None:
        eff = parse_effect(self.db.get("TLC_815"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_n, 1)
        self.assertEqual(eff.summon_cost, 4)

    def test_crystal_core(self) -> None:
        eff = parse_effect(self.db.get("FB_Champs_UNG_067t1"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_plain_taunt(self) -> None:
        card = Card("SYN_TAUNT", "测试", 2, "DRUID", "SPELL",
                    text="使一个随从获得嘲讽")
        eff = parse_effect(card)
        self.assertNotEqual(eff.buff_hp, 3)


if __name__ == "__main__":
    unittest.main()
