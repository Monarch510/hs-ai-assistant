"""复盘快照：场面写进 games.jsonl，只记随从关键字段和武器。"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai.advisor import Advisor, _board_snapshot
from hsai.model import Board, SideState, Unit
from hsai.review import TurnRecord


class BoardSnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def test_snapshot_fields(self) -> None:
        b = Board([SideState(hero_hp=30), SideState(hero_hp=28)], 3, 0, cards=self.db)
        b.sides[0].board.append(Unit("CS2_120", "淡水鳄", atk=4, hp=2, taunt=True))
        b.sides[0].weapon = Unit("CS2_106", "小斧头", atk=3, hp=2)
        b.sides[1].board.append(Unit("CS2_182", "冰风雪人", atk=4, hp=5, divine=True))

        snap = _board_snapshot(b, self.db)
        self.assertEqual(snap["our"], [{"name": "淡水鳄", "atk": 4, "hp": 2,
                                        "card_id": "CS2_120", "cost": 2, "taunt": True}])
        self.assertEqual(snap["opp"], [{"name": "冰风雪人", "atk": 4, "hp": 5,
                                        "card_id": "CS2_182", "cost": 4, "divine": True}])
        self.assertEqual(snap["our_weapon"], {"name": "小斧头", "atk": 3, "durability": 2})
        self.assertIsNone(snap["opp_weapon"])
        self.assertEqual((snap["our_atk"], snap["opp_atk"]), (4, 4))

    def test_empty_board(self) -> None:
        b = Board([SideState(hero_hp=30), SideState(hero_hp=30)], 1, 0, cards=self.db)
        snap = _board_snapshot(b, self.db)
        self.assertEqual(snap["our"], [])
        self.assertEqual(snap["opp"], [])
        self.assertEqual(snap["our_atk"], 0)
        self.assertIsNone(snap["our_weapon"])


class TrackTurnSnapshotTest(unittest.TestCase):
    def test_track_turn_writes_board(self) -> None:
        from types import SimpleNamespace

        adv = Advisor.__new__(Advisor)
        adv.cards = cards_mod.load()
        adv._turn_rec = None
        adv._game_turns = []

        st = SimpleNamespace(
            phase="playing", turn=5,
            effective_turn_owner=lambda: 1, our_id=1,
            sides=lambda: (SimpleNamespace(mana=5, hand=[], hand_count=0, health=30,
                                           class_en="MAGE", board=[], weapon=None),
                           SimpleNamespace(health=28, class_en="MAGE", board=[], weapon=None)),
            turn_actions={5: []}, feed=[], choice_picks=[], turn_hero_targets={5: []},
        )
        snap = {"our": [], "opp": [], "our_weapon": None, "opp_weapon": None,
                "our_atk": 0, "opp_atk": 0}
        adv._track_turn(st, {"board_snapshot": snap, "lines": [{"title": "Test"}]}, None)
        self.assertIsNotNone(adv._turn_rec)
        self.assertEqual(adv._turn_rec.board, snap)
        from dataclasses import asdict
        rec_dict = asdict(adv._turn_rec)
        # asdict 里 board 是快照原样，不带额外层
        self.assertEqual(rec_dict["board"], snap)

        # 没有快照的旧调用不写 board
        adv._turn_rec = None
        adv._track_turn(st, {"lines": []}, None)
        self.assertIsNone(adv._turn_rec.board)


if __name__ == "__main__":
    unittest.main()
