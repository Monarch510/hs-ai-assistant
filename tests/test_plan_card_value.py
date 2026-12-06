"""card_score 单卡分接入出牌建议的用例。

纯函数默认 0（保护 GOLDEN gain=7.31），装配层（advisor）默认非 0。
"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai import policy
from hsai.card_score import effect_strength, scalar
from hsai.model import Board, SideState, Unit


class PlanCardValueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _board(self, *, hand=(), my_units=(), opp_hp=30) -> Board:
        b = Board([SideState(hero_hp=30, mana=10, max_mana=10), SideState(hero_hp=opp_hp)],
                  9, 0, cards=self.db)
        b.sides[0].hand = [self.db.by_name_or_id(n) for n in hand]
        for atk, hp in my_units:
            b.sides[0].board.append(Unit("", "我方随从", atk, hp, attacks_left=1))
        return b

    def _gain(self, **kwargs) -> float:
        return policy.plan_turn(self._board(hand=["淡水鳄"]), self.db, side=0,
                               steps=1, **kwargs)["plan"][0]["gain"]

    def test_golden_unchanged_at_zero(self) -> None:
        base = policy.plan_turn(self._board(hand=["淡水鳄"]), self.db, side=0)
        off = policy.plan_turn(self._board(hand=["淡水鳄"]), self.db, side=0,
                               card_power_scale=0.0)
        # final 是每次新建的 Board 实例，按身份不等，单独剔除后比其余字段
        strip = lambda r: {k: v for k, v in r.items() if k != "final"}
        self.assertEqual(strip(off), strip(base))

    def test_scale_zero_equals_default(self) -> None:
        base = self._gain()
        off = self._gain(card_power_scale=0.0, tag_weights={"站场": 1.0})
        plain = self._gain(tag_weights={"站场": 1.0})
        self.assertAlmostEqual(off, plain)

    def test_positive_scale_adds_scalar(self) -> None:
        """新信号 = scalar(effect_strength(card)) * scale，方向正确。"""
        base = self._gain(tag_weights={"站场": 1.0})
        boosted = self._gain(tag_weights={"站场": 1.0}, card_power_scale=1.0)
        card = self.db.by_name_or_id("淡水鳄")
        expected = scalar(effect_strength(card))
        self.assertAlmostEqual(boosted - base, expected, places=2)

    def test_attack_gets_no_bonus(self) -> None:
        """攻击没有手牌，不该拿到单卡分。"""
        b = self._board(my_units=[(3, 3)])
        base = policy.plan_turn(b, self.db, side=0, tag_weights={"站场": 1.0})
        boosted = policy.plan_turn(b, self.db, side=0, tag_weights={"站场": 1.0},
                                   card_power_scale=5.0)
        self.assertEqual(boosted["gain"], base["gain"])

    def test_lethal_ignores_card_power(self) -> None:
        b = self._board(my_units=[(5, 5)], opp_hp=4)
        base = policy.plan_turn(b, self.db, side=0)
        boosted = policy.plan_turn(b, self.db, side=0, card_power_scale=5.0)
        self.assertEqual(boosted["gain"], 999.0)
        self.assertEqual(boosted["gain"], base["gain"])

    def test_alternatives_inherit_scale(self) -> None:
        """备选路线也透传新旋钮。"""
        b = self._board(hand=["淡水鳄"])
        base = policy.plan_turn(b, self.db, side=0, tag_weights={"站场": 1.0})
        boosted = policy.plan_turn(b, self.db, side=0, tag_weights={"站场": 1.0},
                                   card_power_scale=1.0)
        base_alts = {a["desc"]: a for a in base["alternatives"]}
        boosted_alts = {a["desc"]: a for a in boosted["alternatives"]}
        key = next(d for d in base_alts if "英雄技能" in d)
        self.assertGreater(boosted_alts[key]["gain"], base_alts[key]["gain"])


if __name__ == "__main__":
    unittest.main()
