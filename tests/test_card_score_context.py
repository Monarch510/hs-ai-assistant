"""阶段二：同一张牌在不同局势下的综合分差异。

只测「加权方向」：快攻局势偏即时伤害，控制局势偏连续/全局资源。
不给具体分数设死值——系数会调，方向不能变。
"""

from __future__ import annotations

import unittest

from hsai.cards import Card
from hsai.card_score import score_card
from hsai.tag_weights import Situation


def situation_score(vec, s):
    """阶段二原型：四基准向量 · 局势权重（复用 Situation + tag_weights 的映射）。"""
    from hsai.card_score import _situation_weights

    w = _situation_weights(s)
    return sum(vec[axis] * w[axis] for axis in vec)


def card(text="", *, cost=1, atk=0, health=0, type="SPELL"):
    return Card(id="TEST_C", name="测试牌", cost=cost, type=type,
                atk=atk, health=health, text=text)


class CardScoreContextTest(unittest.TestCase):
    def test_aggro_values_immediate_damage_more(self):
        """快攻局势下，即时伤害牌的综合分高于控制局势。"""
        vec, _ = score_card(card("造成3点伤害"))
        aggro = situation_score(vec, Situation(our_tags=frozenset({"快攻"})))
        control = situation_score(vec, Situation(our_tags=frozenset({"控制"})))
        self.assertGreater(aggro, control)

    def test_control_values_recurring_resource_more(self):
        """控制局势下，连续资源牌的综合分高于快攻局势。"""
        vec, _ = score_card(card("连续3回合，每回合抽一张牌"))
        aggro = situation_score(vec, Situation(our_tags=frozenset({"快攻"})))
        control = situation_score(vec, Situation(our_tags=frozenset({"控制"})))
        self.assertGreater(control, aggro)

    def test_time_type_adjusts_with_situation(self):
        """同时有即时伤害和连续资源的牌：快攻偏伤害、控制偏资源。"""
        vec, contribs = score_card(card("造成3点伤害，连续3回合每回合抽一张牌"))
        self.assertEqual(len(contribs), 2)
        aggro = situation_score(vec, Situation(our_tags=frozenset({"快攻"})))
        control = situation_score(vec, Situation(our_tags=frozenset({"控制"})))
        # 两张极端牌的相对差已在上面测过；这里只钉「两段贡献都在」
        self.assertGreater(aggro, 0)
        self.assertGreater(control, 0)


if __name__ == "__main__":
    unittest.main()
