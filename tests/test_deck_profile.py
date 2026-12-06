"""卡组特征乘数 + 手写卡组计划（先铺垫、再兑现）的用例。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai import cards as cards_mod, decks, policy
from hsai.cards import Card
from hsai.model import Board, SideState, deck_multipliers, deck_weights


class DeckMultipliersTest(unittest.TestCase):
    @staticmethod
    def _db(count: int, *, cost: int, ctype: str) -> dict[str, Card]:
        return {
            f"{ctype}_{i}": Card(id=f"{ctype}_{i}", name=f"{ctype}{i}", cost=cost, type=ctype)
            for i in range(count)
        }

    def test_cheap_minions(self) -> None:
        db = self._db(12, cost=1, ctype="MINION")
        mult = deck_multipliers(list(db), db)
        self.assertAlmostEqual(mult["face"], 1.25)
        self.assertAlmostEqual(mult["fatigue"], 0.7)

    def test_spell_heavy(self) -> None:
        db = self._db(12, cost=3, ctype="SPELL")
        mult = deck_multipliers(list(db), db)
        self.assertAlmostEqual(mult["face"], 1.15)
        self.assertAlmostEqual(mult["hand"], 1.1)

    def test_too_few_cards(self) -> None:
        db = self._db(9, cost=1, ctype="MINION")
        self.assertEqual(deck_multipliers(list(db), db), {})

    def test_deck_weights_clamped(self) -> None:
        db = self._db(12, cost=1, ctype="MINION")
        self.assertEqual(deck_weights(list(db), db, {"face": 2.0})["face"], 2.5)


class PlanBonusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _board(self, hand: list[str]) -> Board:
        b = Board([SideState(hero_hp=30, mana=2, max_mana=2), SideState(hero_hp=30)],
                  2, 0, cards=self.db)
        b.sides[0].hand = [self.db.get(cid) for cid in hand]
        return b

    def _first(self, hand: list[str], plan: dict | None = None) -> str:
        result = policy.plan_turn(self._board(hand), self.db, side=0, steps=1, plan=plan)
        return result["plan"][0]["desc"]

    def test_without_plan_prefers_other_card(self) -> None:
        self.assertIn("秘魔刃豹", self._first(["BE_250", "MEND_506"]))

    def test_plan_enables_disc(self) -> None:
        plan = {"key": ["JAIL_122"], "enablers": ["BE_250"], "bonus": 9.0}
        self.assertIn("圆盘", self._first(["BE_250", "MEND_506"], plan))

    def test_key_already_in_hand_skips_bonus(self) -> None:
        plan = {"key": ["JAIL_122"], "enablers": ["BE_250"], "bonus": 9.0}
        self.assertIn("秘魔刃豹", self._first(["BE_250", "MEND_506", "JAIL_122"], plan))

    def test_unrelated_enabler_skips_bonus(self) -> None:
        plan = {"key": ["JAIL_122"], "enablers": ["X"], "bonus": 9.0}
        self.assertIn("秘魔刃豹", self._first(["BE_250", "MEND_506"], plan))


class WriteDeckMergeTest(unittest.TestCase):
    def test_keeps_handwritten_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "decks"
            with mock.patch.object(decks, "DECKS_DIR", root), \
                    mock.patch.object(decks, "OUR_DECK_JSON", Path(tmp) / "legacy.json"):
                path = decks.write_deck(decks.SavedDeck(
                    deck_id="mine_x", code="", name="x", class_en="MAGE",
                    cards={"A": 1}, plan={"key": ["K"]}, source="mine",
                ), root)
                self.assertEqual(decks.write_deck(decks.SavedDeck(
                    deck_id="mine_x", code="", name="x", class_en="MAGE",
                    cards={"B": 1}, source="mine",
                ), root), path, "同名必须原地更新，不能冒出第二套")
            got = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(got["name"], "x")
        self.assertEqual(got["cards"], ["B"])
        self.assertEqual(got["plan"], {"key": ["K"]})


if __name__ == "__main__":
    unittest.main()
