"""工作单待补牌：时序光环，按表驱动规则建模。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class Patch48Test(unittest.TestCase):
    def test_temporal_aura(self) -> None:
        eff = parse_effect(cards.load().get("TIME_700"))
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_n, eff.summon_atk, eff.summon_hp), (3, 3, 5))

    def test_no_trailing_duration_clause(self) -> None:
        card = Card("T_DRAGON1", "召唤一条龙", 5, "PALADIN", "SPELL",
                    text="在你的回合结束时，召唤一条3/5并具有嘲讽的龙。")
        eff = parse_effect(card)
        self.assertTrue(eff.known)

    def test_reverse_drake(self) -> None:
        # 内置「召唤一条4/4」正则会抓到身材，但我们的 3/5 时序光环规则不能误命中
        card = Card("T_DRAKE", "召唤一条4/4龙", 5, "PALADIN", "SPELL",
                    text="召唤一条4/4的龙。")
        eff = parse_effect(card)
        self.assertEqual((eff.summon_atk, eff.summon_hp), (4, 4))
        self.assertEqual(eff.summon_n, 0)


if __name__ == "__main__":
    unittest.main()
