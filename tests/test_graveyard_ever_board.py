"""墓地只认上过场的随从：发现/抉择的未选选项被销毁进墓地，不能当复活目标。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.powerlog import Event
from hsai.state import (Entity, GameState, T_ZONE, ZONE_GRAVE, ZONE_HAND,
                        ZONE_PLAY, ZONE_SETASIDE)


class GraveyardEverBoardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.st = GameState(cards.load())
        self.st.our_id, self.st.opp_id = 1, 2

    def _put(self, eid: int, card_id: str, zone: int) -> None:
        self.st.entities[eid] = Entity(id=eid, card_id=card_id, controller=1, zone=zone)

    def _zone(self, eid: int, zone: int) -> None:
        self.st.apply(Event("tag_change",
                            {"tag": T_ZONE, "entity": eid, "value": zone}, ""))

    def test_only_ever_board_minions_enter_graveyard(self) -> None:
        # A：从手牌上场，再死亡进墓地 —— 算复活目标
        self._put(30, "CS2_120", ZONE_HAND)
        self._zone(30, ZONE_PLAY)
        self._zone(30, ZONE_GRAVE)
        # B：发现的未选选项从 SETASIDE 直接销毁进墓地，从没上场 —— 不算
        self._put(92, "BE_781", ZONE_SETASIDE)
        self._zone(92, ZONE_GRAVE)

        grave_ids = [g["id"] for g in self.st.sides()[0].graveyard]
        self.assertIn("CS2_120", grave_ids)
        self.assertNotIn("BE_781", grave_ids)

    def test_normal_death_still_listed_after_reset_is_clear(self) -> None:
        # 反向：正常死亡的我方随从仍在墓地，过滤没把墓地清成空
        self._put(31, "CS2_182", ZONE_HAND)
        self._zone(31, ZONE_PLAY)
        self._zone(31, ZONE_GRAVE)
        grave_ids = [g["id"] for g in self.st.sides()[0].graveyard]
        self.assertEqual(grave_ids, ["CS2_182"])

        self.st.reset()
        self.assertEqual(self.st._ever_board, set())
        self.assertEqual(self.st.sides()[0].graveyard, [])


if __name__ == "__main__":
    unittest.main()
