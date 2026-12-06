"""card_score 单卡分接入留牌的用例。

纯函数默认 0（保护无 situation 的逐字节锚值），装配层（advisor）默认非 0。
"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai import mulligan
from hsai.advisor import Advisor
from hsai.infer import Candidate, Prediction
from hsai.tag_weights import Situation


class MulliganCardValueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _hand(self, *names: str):
        return [self.db.by_name_or_id(n) for n in names]

    @staticmethod
    def _pred(tags: list[str]) -> Prediction:
        return Prediction(name="快攻战", candidates=[Candidate("x", "快攻战", 0.9, "战士", tags)])

    @staticmethod
    def _sit() -> Situation:
        return Situation(opp_style=frozenset({"快攻"}), phase="mulligan")

    def test_scale_zero_keeps_situation_score(self) -> None:
        """传 0 时与不传逐字节一致（situation 分支）。"""
        hand = self._hand("寒冰箭", "火球术", "森金持盾卫士")
        base = mulligan.advise(hand, cards=self.db, situation=self._sit())
        off = mulligan.advise(hand, cards=self.db, situation=self._sit(), card_power_scale=0.0)
        self.assertEqual(off, base)

    def test_no_situation_ignores_card_power(self) -> None:
        """没有 situation 时新信号不生效，保护 EXPECTED_A/B 那条回归锚。"""
        hand = self._hand("寒冰箭", "火球术", "森金持盾卫士")
        plain = mulligan.advise(hand, cards=self.db, prediction=self._pred(["快攻"]))
        boosted = mulligan.advise(hand, cards=self.db, prediction=self._pred(["快攻"]),
                                  card_power_scale=5.0)
        self.assertEqual(boosted, plain)

    def test_positive_scale_raises_high_value_card(self) -> None:
        """单卡分高的牌（伤害高）随旋钮涨分，方向正确。"""
        fireball = mulligan.advise(self._hand("火球术"), cards=self.db,
                                   situation=self._sit(), card_power_scale=0.0)[0]["score"]
        boosted = mulligan.advise(self._hand("火球术"), cards=self.db,
                                  situation=self._sit(), card_power_scale=2.0)[0]["score"]
        self.assertGreater(boosted, fireball)

    def test_bonus_is_capped(self) -> None:
        """新信号并入 bonus 后同样吃 ±MULLIGAN_BONUS_CAP。"""
        fireball = mulligan.advise(self._hand("火球术"), cards=self.db,
                                   situation=self._sit(), card_power_scale=0.0)[0]["score"]
        huge = mulligan.advise(self._hand("火球术"), cards=self.db,
                               situation=self._sit(), card_power_scale=1000.0)[0]["score"]
        self.assertLessEqual(huge - fireball, mulligan.MULLIGAN_BONUS_CAP)

    def test_advisor_card_power_on_by_default(self) -> None:
        """装配层默认开启：Advisor 的旋钮非 0。"""
        self.assertGreater(Advisor(self.db).card_power_scale, 0.0)


if __name__ == "__main__":
    unittest.main()
