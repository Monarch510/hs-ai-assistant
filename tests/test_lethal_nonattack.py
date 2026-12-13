"""非攻击手段（戈霍恩战吼偷血）凑出的斩杀也要被识别。

max_face_damage 只算随从攻击/直伤法术/英雄技能，看不见战吼；
plan_turn 走 _lethal_sequence 找到的斩杀，必须把 lethal 标成 True。
"""

from __future__ import annotations

import unittest

from hsai import cards, policy
from hsai.model import Board, SideState, Unit

DB = cards.load()


def _board(opp_hp: int) -> Board:
    return Board([SideState(hero_hp=30, mana=8, max_mana=8),
                  SideState(hero_hp=opp_hp)], 9, 0, cards=DB)


class NonAttackLethalTest(unittest.TestCase):
    def test_battlecry_lethal_is_flagged(self) -> None:
        b = _board(5)
        b.sides[0].hand = [DB.by_name_or_id("戈霍恩")]
        r = policy.plan_turn(b, DB, side=0, steps=5)
        self.assertIs(r["lethal"]["lethal"], True)
        self.assertGreaterEqual(r["lethal"]["damage"], 5)
        self.assertIn("戈霍恩", r["plan"][0]["desc"])

    def test_not_lethal_when_hero_has_more_hp(self) -> None:
        b = _board(20)
        b.sides[0].hand = [DB.by_name_or_id("戈霍恩")]
        r = policy.plan_turn(b, DB, side=0, steps=5)
        self.assertIs(r["lethal"]["lethal"], False)
        self.assertEqual(r["lethal"]["damage"], 0)

    def test_steal_hits_low_hp_minion_not_lethal(self) -> None:
        # 偷血打的是「生命值最低的敌人」：1/1 随从比 5 血英雄更低，偷不到脸
        b = _board(5)
        b.sides[0].hand = [DB.by_name_or_id("戈霍恩")]
        b.sides[1].board.append(Unit("", "小随从", atk=1, hp=1))
        r = policy.plan_turn(b, DB, side=0, steps=5)
        self.assertIs(r["lethal"]["lethal"], False)


if __name__ == "__main__":
    unittest.main()
