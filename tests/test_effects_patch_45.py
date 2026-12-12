"""工作单待补牌：慢动作按敌方增费建模，别再显示「未建模」。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class SlowMotionTest(unittest.TestCase):
    def test_slow_motion(self) -> None:
        eff = parse_effect(cards.load().get("TIME_716"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.cost_delta_opp, 1)
        # 表驱动只搬数值不搬 scope，与 CAP_404 强力裁决同口径；引擎不结算该费用、仅记录
        self.assertEqual(eff.scope, "target")

    def test_reverse_self_cost_up(self) -> None:
        card = Card("T_COST_UP_SELF", "自我加费", 2, "WARRIOR", "SPELL",
                    text="下个回合，你的手牌法力值消耗增加（2）点。")
        eff = parse_effect(card)
        self.assertEqual(eff.cost_delta_opp, 0)

    def test_oath_aura(self) -> None:
        eff = parse_effect(cards.load().get("BE_146"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_resistance_aura(self) -> None:
        eff = parse_effect(cards.load().get("TTN_851"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.cost_delta_opp, 1)


if __name__ == "__main__":
    unittest.main()
