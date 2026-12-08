"""条件消灭牌的目标必须合法，不能给出点不出去的「解第N位」。"""

from __future__ import annotations

import unittest

from hsai import cards, policy
from hsai.model import Board, SideState, Unit


def _board() -> Board:
    db = cards.load()
    return Board([SideState(hero_hp=30, mana=10, max_mana=10), SideState(hero_hp=30)],
                 5, 0, cards=db)


def _by_id(db, card_id: str):
    return next((c for c in db.by_id.values() if c.id == card_id), None)


class LegendaryDestroyTargetsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = cards.load()
        self.legend = _by_id(self.db, "AT_009")       # 罗宁，传说随从
        self.normal = _by_id(self.db, "BE_994")       # 石头穴居人，非传说
        if self.legend is None or self.normal is None:
            self.skipTest("卡库缺少测试随从")

    def _descs(self, hand_id: str, foe) -> list[str]:
        b = _board()
        b.sides[0].hand = [_by_id(self.db, hand_id)]
        b.sides[1].board.append(Unit(foe.id, foe.name, 2, 3, attacks_left=0))
        return [a.desc for a in policy.legal_actions(b, 0, self.db)
                if a.kind == "play" and "解" in a.desc]

    def test_legendary_only_destroy_ignores_normal_minion(self) -> None:
        """迦罗娜的奋战只能消灭传说随从，对普通随从不给解场动作。"""
        self.assertEqual(self._descs("CATA_203", self.normal), [])

    def test_legendary_only_destroy_targets_legendary(self) -> None:
        """对面有传说随从时，解场动作要指向那一只。"""
        descs = self._descs("CATA_203", self.legend)
        self.assertEqual(len(descs), 1)
        self.assertIn("罗宁", descs[0])
        self.assertIn("解第1位", descs[0])

    def test_non_legendary_destroy_ignores_legendary(self) -> None:
        """转生（消灭非传说随从）对面只有传说随从时不给解场动作。"""
        self.assertEqual(self._descs("WON_335", self.legend), [])


if __name__ == "__main__":
    unittest.main()
