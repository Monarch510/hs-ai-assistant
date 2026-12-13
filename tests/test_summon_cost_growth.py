"""美味奶酪：在手牌里每过一回合，召唤物费用 +1（NUM_TURNS_IN_HAND）。"""

from __future__ import annotations

import unittest
from dataclasses import replace

from hsai import cards
from hsai.advisor import board_from_state
from hsai.model import parse_effect
from hsai.state import ZONE_HAND, Entity, GameState


class SummonCostGrowthTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = cards.load()

    def test_no_turns_in_hand_keeps_base_cost(self) -> None:
        card = replace(self.db.get("VAC_955t"), turns_in_hand=0)
        self.assertEqual(parse_effect(card).summon_cost, 1)

    def test_two_turns_in_hand_raises_summon_cost(self) -> None:
        card = replace(self.db.get("VAC_955t"), turns_in_hand=2)
        eff = parse_effect(card)
        self.assertEqual(eff.summon_cost, 3)
        self.assertEqual(card.cost, 2)

    def test_unrelated_card_unchanged(self) -> None:
        card = replace(self.db.get("WW_053"), turns_in_hand=3)
        self.assertEqual(parse_effect(card).summon_cost, 0)

    def test_board_from_state_carries_turns_in_hand(self) -> None:
        st = GameState(self.db)
        st.our_id, st.opp_id = 1, 2
        st.turn = 3
        st.turn_owner = 1
        st.player_ids = {1: 10}
        st.entities[10] = Entity(10, tags={"PLAYER_ID": 1})
        st.entities[20] = Entity(20, card_id="VAC_955t", controller=1, zone=ZONE_HAND,
                                 tags={"NUM_TURNS_IN_HAND": 2})
        board = board_from_state(st)
        self.assertEqual(board.sides[0].hand[0].turns_in_hand, 2)


if __name__ == "__main__":
    unittest.main()
