"""萤光虫群 → 瓶装萤光：溢出存瓶，按余量召唤。"""

from __future__ import annotations

import unittest

from hsai import cards, powerlog
from hsai.model import Board, SideState, Unit
from hsai.policy_actions import Action, apply_action
from hsai.state import Entity, GameState, T_ZONE, ZONE_HAND, ZONE_PLAY


class GlowflyBottleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _board(self, n_on_board: int = 0) -> Board:
        b = Board([SideState(hero_hp=30, mana=10, max_mana=10), SideState(hero_hp=30)],
                  9, 0, cards=self.db)
        b.sides[0].board = [Unit("", "占位", 1, 1, attacks_left=0) for _ in range(n_on_board)]
        return b

    def _play(self, b: Board, name: str) -> Board:
        card = self.db.by_name_or_id(name)
        b.sides[0].hand = [card]
        return apply_action(b, 0, Action("play", card_idx=0), self.db)

    def test_empty_board_swarm_bottles_three(self) -> None:
        b = self._play(self._board(), "萤光虫群")
        self.assertEqual(len(b.sides[0].board), 7)
        self.assertEqual(b.sides[0].glowfly_bottle, 3)

    def test_two_on_board_bottles_five(self) -> None:
        b = self._play(self._board(2), "萤光虫群")
        self.assertEqual(len(b.sides[0].board), 7)
        self.assertEqual(b.sides[0].glowfly_bottle, 5)

    def test_bottle_spends_bottled_count_and_clears(self) -> None:
        b = self._board()
        b.sides[0].glowfly_bottle = 3
        b = self._play(b, "瓶装萤光")
        self.assertEqual(len(b.sides[0].board), 3)
        self.assertEqual(b.sides[0].glowfly_bottle, 0)
        b = self._play(b, "瓶装萤光")  # 余量 0 时走卡面 summon_count=1
        self.assertEqual(len(b.sides[0].board), 4)

    def test_state_tracks_both_players_independently(self) -> None:
        st = GameState(self.db)
        st.our_id, st.opp_id = 1, 2
        for eid, ctrl in ((101, 1), (102, 2)):
            st.entities[eid] = Entity(id=eid, card_id="WW_052", controller=ctrl,
                                      zone=ZONE_HAND, tags={T_ZONE: ZONE_HAND})
            st.apply(powerlog.Event(
                "tag_change",
                {"tag": T_ZONE, "entity": eid, "value": ZONE_PLAY}, ""))
        self.assertEqual(st.glowfly_bottle[1], 3)
        self.assertEqual(st.glowfly_bottle[2], 3)
        st.reset()
        self.assertEqual(st.glowfly_bottle, {})


if __name__ == "__main__":
    unittest.main()
