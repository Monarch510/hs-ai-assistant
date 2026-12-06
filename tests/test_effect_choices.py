"""抉择牌：两支分开解析，结算时按场面选一支。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import Board, SideState
from hsai.model_effects import parse_effect
from hsai.model_units import Unit


class ChoiceParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_edr463_branches(self) -> None:
        card = self.db.get("EDR_463")
        if card is None:
            self.skipTest("卡库里没有 EDR_463")
        eff = parse_effect(card)
        self.assertTrue(eff.choose_one)
        self.assertEqual(len(eff.choices), 2)
        first, second = eff.choices
        self.assertTrue(first.destroy)
        self.assertEqual(first.min_atk, 3)
        self.assertEqual(second.summon_costs, [2])
        # 扁平字段只能来自一支，不能既消灭又召唤
        self.assertFalse(eff.destroy and eff.summon_self)

    def test_plain_card_not_choice(self) -> None:
        eff = parse_effect(Card(id="TEST_1", name="普通牌", type="SPELL", cost=1,
                                text="造成2点伤害。"))
        self.assertFalse(eff.choose_one)
        self.assertEqual(eff.choices, ())


class ChoiceApplyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()
        cls.card = cls.db.get("EDR_463")

    def test_enemy_minion_destroy_branch(self) -> None:
        if self.card is None:
            self.skipTest("卡库里没有 EDR_463")
        eff = parse_effect(self.card)
        me = SideState()
        foe = SideState(board=[Unit(card_id="", name="敌方随从", atk=2, hp=3, attacks_left=0)])
        board = Board([me, foe], cards=self.db)
        board.apply_effect(eff, me, foe.board[0])
        self.assertEqual(len([u for u in foe.board if u.alive]), 0)
        self.assertEqual(len(me.board), 0)

    def test_empty_enemy_summon_branch(self) -> None:
        if self.card is None:
            self.skipTest("卡库里没有 EDR_463")
        eff = parse_effect(self.card)
        me = SideState()
        foe = SideState()
        board = Board([me, foe], cards=self.db)
        board.apply_effect(eff, me, None)
        self.assertEqual(len(foe.board), 0)
        summoned = [u for u in me.board if u.alive]
        self.assertEqual(len(summoned), 1)
        self.assertEqual(self.db.get(summoned[0].card_id).cost, 2)


if __name__ == "__main__":
    unittest.main()
