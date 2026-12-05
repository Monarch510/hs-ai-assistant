"""留牌阈值与理由文案：4 费不至于「几乎全留」，没对位信息时理由也要说人话。

原来 KEEP_THRESHOLD=55 而 0–3 费基础分 74/80/76/64、4 费 52——
55 这条线刚好把 4 费也放进来，起手拿到什么都判「留」；
三张牌的理由还都可能是同一句「费用曲线尚可」，看不出引擎比较了什么。
"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai import mulligan
from hsai.infer import Candidate, Prediction


def _aggro() -> Prediction:
    return Prediction(
        name="快攻战", candidates=[Candidate("x", "快攻战", 0.9, "战士", ["快攻"])]
    )


class MulliganThresholdTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _rows(self, *names: str, **kwargs) -> dict[str, dict]:
        hand = [self.db.by_name_or_id(n) for n in names]
        self.assertTrue(all(hand), f"卡牌库缺牌：{names}")
        return {r["name"]: r for r in mulligan.advise(hand, cards=self.db, **kwargs)}

    def test_four_cost_is_not_auto_kept(self) -> None:
        # 没有对位信息时，4 费白板起手不能自动算「留」，否则等于没判断
        rows = self._rows("火球术")
        self.assertEqual(rows["火球术"]["action"], "toss")

    def test_cheap_cards_are_still_kept(self) -> None:
        rows = self._rows("背刺", "寒冰箭")
        self.assertEqual(rows["背刺"]["action"], "keep")
        self.assertEqual(rows["寒冰箭"]["action"], "keep")

    def test_three_cost_kept_against_aggro(self) -> None:
        # 对快攻时 3 费能换到前期节奏，该留
        rows = self._rows("黑暗执事", prediction=_aggro())
        self.assertEqual(rows["黑暗执事"]["action"], "keep")

    def test_plain_reason_mentions_the_card_cost(self) -> None:
        # 没有别的理由时必须说清「为什么」，不能只丢一句和卡无关的套话
        rows = self._rows("黑暗执事")
        reason = rows["黑暗执事"]["reason"]
        self.assertTrue(reason)
        self.assertNotEqual(reason, "费用曲线尚可")
        self.assertIn("3", reason)

    def test_two_cards_do_not_share_one_generic_reason(self) -> None:
        rows = self._rows("背刺", "黑暗执事")
        self.assertNotEqual(rows["背刺"]["reason"], rows["黑暗执事"]["reason"])


if __name__ == "__main__":
    unittest.main()
