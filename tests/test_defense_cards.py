"""防对面的牌：把清场/单解风险落到「可能是哪几张牌」，不是只报一个概率。"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai.advisor import Advisor
from hsai.infer import Prediction


class DefenseCardNamesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _adv(self) -> Advisor:
        # _defense 只读 self.cards，不用走完整构造（会加载卡组库/元数据）
        adv = Advisor.__new__(Advisor)
        adv.cards = self.db
        return adv

    def _snap(self, *, board: int = 0, mana: int = 6) -> dict:
        return {
            "our": {"board": [{"name": f"随从{i}", "atk": 6} for i in range(board)]},
            "opp": {"hand_count": 4, "deck_count": 12, "max_mana": mana},
        }

    def test_aoe_line_names_possible_clear_cards(self) -> None:
        pred = Prediction(aoe_risk=0.6, remaining={"AT_025": 2.0})  # 黑暗交易：群解
        lines = self._adv()._defense(None, pred, self._snap(board=3))
        self.assertTrue(any("清场" in line and "黑暗交易" in line for line in lines), lines)
        self.assertTrue(any("可能：" in line for line in lines), lines)

    def test_single_removal_line_names_possible_cards(self) -> None:
        pred = Prediction(removal_risk=0.7, remaining={"AT_004": 2.0})  # 奥术冲击：单解
        lines = self._adv()._defense(None, pred, self._snap())
        self.assertTrue(any("单解" in line and "奥术冲击" in line for line in lines), lines)

    def test_removal_card_is_not_listed_as_aoe(self) -> None:
        pred = Prediction(aoe_risk=0.6, remaining={"AT_004": 2.0})
        lines = self._adv()._defense(None, pred, self._snap(board=3))
        aoe_lines = [line for line in lines if "清场" in line]
        self.assertTrue(aoe_lines)
        self.assertFalse(any("奥术冲击" in line for line in aoe_lines), lines)

    def test_unaffordable_card_is_not_listed(self) -> None:
        pred = Prediction(aoe_risk=0.6, remaining={"AT_025": 2.0})  # 4 费
        lines = self._adv()._defense(None, pred, self._snap(board=3, mana=2))
        self.assertTrue(any("清场" in line for line in lines), lines)
        self.assertFalse(any("可能：" in line for line in lines), lines)

    def test_empty_remaining_keeps_old_lines(self) -> None:
        pred = Prediction(aoe_risk=0.6, removal_risk=0.7)
        lines = self._adv()._defense(None, pred, self._snap(board=3))
        self.assertTrue(any("清场" in line for line in lines), lines)
        self.assertTrue(any("单解" in line for line in lines), lines)
        self.assertFalse(any("可能：" in line for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
