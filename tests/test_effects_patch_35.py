"""两张占位效果牌：加速光环 / 欢迎回家，只标 known，不产生即时效果。"""

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model_effects import parse_effect


class PlaceholderRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _parse(self, cid: str):
        card = self.db.get(cid)
        if card is None:
            self.skipTest(f"卡库里没有 {cid}")
        return parse_effect(card)

    def test_accelerated_halo(self) -> None:
        eff = self._parse("END_011")
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_welcome_home(self) -> None:
        eff = self._parse("TIME_EVENT_997")
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_no_temporary_keyword(self) -> None:
        eff = parse_effect(Card(id="T_NO_TEMP", name="测试", type="SPELL", cost=1,
                                text="在你的回合开始时，获得一个法力水晶。"))
        self.assertNotEqual(eff.scope, "none")

    def test_reopen_location_not_immediate_summon(self) -> None:
        eff = parse_effect(Card(id="T_LOC", name="测试", type="SPELL", cost=1,
                                text="重新开启一个地标"))
        self.assertEqual(eff.scope, "none")
        self.assertEqual(eff.damage, 0)
        self.assertEqual(eff.summon_atk, 0)
        self.assertEqual(eff.summon_hp, 0)
        self.assertEqual(eff.summon_n, 0)


if __name__ == "__main__":
    unittest.main()
