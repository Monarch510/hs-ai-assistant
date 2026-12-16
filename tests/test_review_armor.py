"""game record 要把护甲和血量分开记：复盘 AI 不该回日志猜血/甲。"""

from __future__ import annotations
import unittest
from dataclasses import asdict
from types import SimpleNamespace

from hsai import review
from hsai.advisor import Advisor, _turn_as_dict


def _side(hp: int, armor: int) -> SimpleNamespace:
    return SimpleNamespace(health=hp, armor=armor, mana=0, hand=[], hand_count=0,
                           class_en="MAGE", board=[])


class _State:
    def __init__(self, turn: int = 1) -> None:
        self.turn = turn
        self.phase = "playing"
        self.our_id = 1

    def effective_turn_owner(self) -> int:
        return 1

    def sides(self):
        return _side(30, 5), _side(7, 10)


class ReviewArmorTest(unittest.TestCase):
    def test_turn_record_carries_armor(self) -> None:
        rec = review.TurnRecord(turn=1, our_hp=30, our_armor=5,
                                opp_hp=7, opp_armor=0)
        d = asdict(rec)
        self.assertEqual((d["our_armor"], d["opp_armor"]), (5, 0))
        self.assertEqual(_turn_as_dict(rec)["our_armor"], 5)

    def test_record_turn_writes_armor(self) -> None:
        adv = Advisor(None)
        adv._game_turns = []
        adv._track_turn(_State(), {"lines": []}, None)
        rec = adv._turn_rec
        self.assertEqual((rec.our_armor, rec.opp_armor), (5, 10))
        # 同一回合内叠甲也要更新到最终记录
        rec.our_armor, rec.opp_armor = 0, 0
        adv._track_turn(_State(), {"lines": []}, None)
        self.assertEqual((rec.our_armor, rec.opp_armor), (5, 10))

    def test_hp_curve_old_and_new_records(self) -> None:
        old = [{"turn": 1, "our_hp": 30, "opp_hp": 30}]
        self.assertEqual(review._hp_curve(old), "T1 30/30")
        new = [{"turn": 2, "our_hp": 30, "our_armor": 5,
                "opp_hp": 20, "opp_armor": 10}]
        self.assertEqual(review._hp_curve(new), "T2 30+5/20+10")
        zero = [{"turn": 19, "our_hp": 7, "our_armor": 0,
                 "opp_hp": 7, "opp_armor": 0}]
        self.assertEqual(review._hp_curve(zero), "T19 7+0/7+0")


if __name__ == "__main__":
    unittest.main()
