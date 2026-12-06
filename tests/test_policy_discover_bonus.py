"""发现/拼装牌不能因为「手牌 -1」被英雄技能压过（本局融冰而出的问题）。"""

import unittest

from hsai import cards as cards_mod
from hsai import policy
from hsai.model import Board, SideState, Unit


class DiscoverCreditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = cards_mod.load()

    def _board(self, hero_power):
        b = Board([SideState(hero_hp=30, mana=2, max_mana=2, hero_class="MAGE",
                             hero_power=hero_power),
                   SideState(hero_hp=30)], turn=4, active=0, cards=self.db)
        b.sides[0].hand = [self.db.get("BE_257")]
        b.sides[1].board.append(Unit("", "捉鬼专家", 3, 8, attacks_left=0))
        return b

    def test_discover_spell_beats_hero_power_on_high_hp_minion(self):
        hp = self.db.by_name.get("火焰冲击")
        spell = self.db.get("BE_257")
        if hp is None or spell is None:
            self.skipTest("卡库缺火焰冲击/BE_257")
        res = policy.plan_turn(self._board(hp), self.db, side=0, steps=2)
        self.assertTrue(res["plan"], res)
        self.assertIn("融冰而出", res["plan"][0]["desc"])


if __name__ == "__main__":
    unittest.main()
