"""阶段一单卡评分：钉住四基准、时间乘除、费用效率的合同。

断言以「结构 + 相对关系」为主；启发式数值只钉设计文档里明确写死的例子
（连续 N 乘 N、延迟 N 不乘），不给未来的调参制造假精确。
"""

from __future__ import annotations

import unittest

from hsai.cards import Card
from hsai.card_score import (
    AXES,
    DEFAULT_AXIS_WEIGHTS,
    INSTANT,
    RECURRING,
    DELAY,
    GLOBAL,
    Contribution,
    effect_strength,
    efficiency,
    scalar,
    score_card,
)


def card(text="", *, cost=1, type="SPELL", atk=0, health=0, mechanics=(), name="测试牌"):
    return Card(id="TEST_001", name=name, cost=cost, type=type,
                atk=atk, health=health, text=text, mechanics=tuple(mechanics))


class CardScoreTest(unittest.TestCase):
    def test_four_axes_are_separate(self):
        """伤害与治疗分属不同分量，不相互抵消。"""
        vec, _ = score_card(card("造成3点伤害，恢复3点生命值"))
        self.assertEqual(tuple(vec), AXES)
        self.assertEqual(vec["伤害"], 3)
        self.assertEqual(vec["治疗"], 3)
        self.assertEqual(vec["场面"], 0)
        self.assertEqual(vec["资源"], 0)

    def test_recurring_draw_multiplies_by_n(self):
        """连续 3 回合每回合抽 1 张 → 资源数值 = 3（真触发 3 次）。"""
        vec, contribs = score_card(card("连续3回合，每回合抽一张牌"))
        self.assertEqual(vec["资源"], 3)
        draws = [c for c in contribs if c.axis == "资源"]
        self.assertEqual(len(draws), 1)
        self.assertEqual(draws[0].time, RECURRING)
        self.assertEqual(draws[0].n, 3)
        self.assertEqual(draws[0].value, 3)

    def test_delay_draw_does_not_multiply(self):
        """3 回合后抽 1 张 → 资源数值 = 1，N=3 只留作阶段二打折。"""
        vec, contribs = score_card(card("3回合后，抽一张牌"))
        self.assertEqual(vec["资源"], 1)
        draws = [c for c in contribs if c.axis == "资源"]
        self.assertEqual(len(draws), 1)
        self.assertEqual(draws[0].time, DELAY)
        self.assertEqual(draws[0].n, 3)
        self.assertEqual(draws[0].value, 1)

    def test_global_buff_uses_beneficiaries(self):
        """常驻光环：按「预期受益单位数 × 单次」估，不按一次算。"""
        vec, contribs = score_card(card("你的其他随从获得+1/+1", mechanics=("AURA",)))
        self.assertGreater(vec["场面"], 2)
        buffs = [c for c in contribs if c.axis == "场面"]
        self.assertTrue(any(c.time == GLOBAL for c in buffs))
        self.assertEqual(vec["场面"], sum(c.value for c in buffs))

    def test_instant_damage(self):
        """即时伤害：原值，不乘。"""
        vec, contribs = score_card(card("造成3点伤害"))
        self.assertEqual(vec["伤害"], 3)
        self.assertEqual(contribs[0].time, INSTANT)

    def test_minion_body_counts_as_board(self):
        """随从身材本身算场面价值。"""
        vec, _ = score_card(card("", cost=2, type="MINION", atk=2, health=3))
        self.assertGreaterEqual(vec["场面"], 5)

    def test_contributions_sum_to_vector(self):
        """贡献清单按基准求和必须等于向量（阶段二靠它重新加权）。"""
        c = card("造成3点伤害，恢复2点生命值，抽一张牌")
        vec, contribs = score_card(c)
        for axis in AXES:
            self.assertAlmostEqual(vec[axis], sum(x.value for x in contribs if x.axis == axis))

    def test_efficiency_is_strength_over_cost_plus_one(self):
        """费用效率 = 强度 ÷ (费用+1)，与强度一强一省。"""
        cheap = card("造成3点伤害", cost=1)
        pricey = card("造成3点伤害", cost=7)
        self.assertEqual(efficiency(cheap), 3 / 2)
        self.assertEqual(efficiency(pricey), 3 / 8)
        self.assertGreater(efficiency(cheap), efficiency(pricey))

    def test_scalar_is_weighted_dot_product(self):
        """合成标量 = 向量 · 权重。"""
        vec, _ = score_card(card("造成3点伤害，抽一张牌"))
        expected = vec["伤害"] * DEFAULT_AXIS_WEIGHTS["伤害"] + vec["资源"] * DEFAULT_AXIS_WEIGHTS["资源"]
        self.assertAlmostEqual(scalar(vec), expected)
        self.assertAlmostEqual(scalar(vec, {"伤害": 10.0}), vec["伤害"] * 10.0 + vec["资源"] * DEFAULT_AXIS_WEIGHTS["资源"])

    def test_convenience_and_dataclass(self):
        """effect_strength 是 score_card 的便捷包装；Contribution 不可变。"""
        c = card("造成3点伤害")
        self.assertEqual(effect_strength(c), score_card(c)[0])
        con = Contribution("伤害", 3.0, INSTANT, 0)
        with self.assertRaises(Exception):
            con.value = 5.0


if __name__ == "__main__":
    unittest.main()
