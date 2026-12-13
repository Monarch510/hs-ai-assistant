"""解掉对面光环随从要额外加分：它还每回合给其余随从加攻。"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai import policy
from hsai.model import Board, SideState, Unit
from hsai.policy_plan import _aura_kill_bonus


class AuraPriorityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def test_no_aura_bonus(self) -> None:
        b = Board([SideState(hero_hp=30), SideState(hero_hp=30)], 3, 0, cards=self.db)
        b.sides[1].board.append(Unit("CS2_120", "淡水鳄", atk=4, hp=2))
        b.sides[1].board.append(Unit("CS2_182", "冰风雪人", atk=4, hp=5))
        after = b.clone()
        after.sides[1].board[0].alive = False
        self.assertEqual(_aura_kill_bonus(b, after, 0, self.db), 0.0)

    def test_plan_prefers_killing_aura_minion(self) -> None:
        # 对面 雷欧克(2/4 光环) + 两只小随从；我方 4/5，能一击打死雷欧克
        b = Board([SideState(hero_hp=30, mana=10, max_mana=10), SideState(hero_hp=30)],
                  3, 0, cards=self.db)
        b.sides[0].board.append(Unit("", "冲锋随从", atk=4, hp=5, charge=True))
        b.sides[1].board.append(Unit("NEW1_033", "雷欧克", atk=2, hp=4))
        b.sides[1].board.append(Unit("CS2_171", "石牙野猪", atk=2, hp=1))
        b.sides[1].board.append(Unit("CS2_182", "冰风雪人", atk=4, hp=5))

        result = policy.plan_turn(b, self.db, side=0, steps=1)
        plan = result["plan"]
        self.assertTrue(plan)
        # 雷欧克死掉，整条路线第一步打的就是它；光环加分 > 打小随从的收益
        self.assertIn("雷欧克", plan[0]["desc"])

        # 直接验证加分：击杀光环随从时为正
        after = b.clone()
        after.sides[1].board[0].alive = False
        self.assertGreater(_aura_kill_bonus(b, after, 0, self.db), 0.0)


if __name__ == "__main__":
    unittest.main()
