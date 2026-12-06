"""card_score 单卡分接入发现/抉择的用例。

纯函数默认 0（保护 fast==slow 锚值），装配层（ui_ai）默认非 0。
"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai import policy
from hsai.model import Board, SideState


class ChoiceCardValueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _board(self) -> Board:
        return Board([SideState(hero_hp=30, mana=10, max_mana=10), SideState(hero_hp=30)],
                     5, 0, cards=self.db)

    def _score(self, name: str, **kwargs) -> float:
        card = self.db.by_name_or_id(name)
        return policy.score_choice(card, None, self._board(), 0, 10, **kwargs)[0]

    def test_scale_zero_keeps_existing_score(self) -> None:
        """传 0 时与不传逐字节一致。"""
        base = self._score("火球术")
        off = self._score("火球术", card_power_scale=0.0)
        self.assertAlmostEqual(off, base)

    def test_unknown_effect_not_rewarded(self) -> None:
        """合成 Effect(known=False) 时新信号也不加分，保 fast==slow。"""
        card = self.db.by_name_or_id("火球术")
        from hsai.model_effects import Effect
        b = self._board()
        fast = policy.score_choice(card, Effect(known=False, damage=6, scope="target"),
                                   b, 0, 10, opp_fast=True, card_power_scale=1.0)[0]
        slow = policy.score_choice(card, Effect(known=False, damage=6, scope="target"),
                                   b, 0, 10, opp_fast=False, card_power_scale=1.0)[0]
        self.assertAlmostEqual(fast, slow)

    def test_positive_scale_raises_value(self) -> None:
        fireball = self._score("火球术", card_power_scale=1.0)
        plain = self._score("火球术")
        self.assertGreater(fireball, plain)

    def test_card_value_kwarg_used_directly(self) -> None:
        """直接传 card_value 时按旋钮放大，不重新 parse_effect。"""
        card = self.db.by_name_or_id("火球术")
        b = self._board()
        base = policy.score_choice(card, None, b, 0, 10, card_value=5.0,
                                   card_power_scale=0.0)[0]
        boosted = policy.score_choice(card, None, b, 0, 10, card_value=5.0,
                                      card_power_scale=1.0)[0]
        self.assertAlmostEqual(boosted - base, 5.0)

    def test_pick_choice_accepts_scale(self) -> None:
        """pick_choice 接收旋钮且不改变返回结构。"""
        opts = [{"name": "火球术"}, {"name": "治疗之触"}]
        idx, why, gap = policy.pick_choice(opts, self._board(), self.db, 0, 10,
                                          card_power_scale=1.0)
        self.assertIn(idx, (0, 1))
        self.assertIsInstance(why, str)
        self.assertIsInstance(gap, float)


if __name__ == "__main__":
    unittest.main()
