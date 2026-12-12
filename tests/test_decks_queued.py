"""load_queued 从 Decks.log 读「这局用的牌组」时，deck_id 不能被日志时间戳污染。

Decks.log 每行都带 `I 13:14:06.6737988 ` 前缀；若按第一个 ":" 切，
取到的是 `07:17.3587479 # Deck ID: 9598...` 而不是纯数字 id。
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai import cards, decks


class _Resolved:
    size = 30
    card_class = "MAGE"
    counts = {"CS2_029": 2}
    unknown = ()


class QueuedDeckIdTest(unittest.TestCase):
    def setUp(self) -> None:
        decks._QUEUED_CACHE.pop("key", None)

    def test_deck_id_is_pure_number(self) -> None:
        text = "\n".join([
            "I 15:07:17.3587479 Finding Game With Deck:",
            "I 15:07:17.3587479 ### 法师",
            "I 15:07:17.3587479 # Deck ID: 9598823130",
            "I 15:07:17.3587479 AAECAZirBAbDgwfRwwf6xAek2QeR2wfY8AcM8dME0aYH5LIHy7YHksQH6MQH8MQH88QH9MQH+8QHifYHv4wIAAA=",
        ])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "Decks.log"
            p.write_text(text, encoding="utf-8")
            with mock.patch.object(decks, "find_decks_log", return_value=p), \
                 mock.patch.object(decks.deckcode, "decode", return_value=object()), \
                 mock.patch.object(decks.deckcode, "resolve", return_value=_Resolved()):
                out = decks.load_queued(cards.CardDB([]))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].deck_id, "9598823130")
        self.assertEqual(out[0].name, "法师")


class ArenaParseTest(unittest.TestCase):
    """竞技场局头要认、名字用中文职业兜底、不串行；parse_text 不把竞技场写库。"""

    def setUp(self) -> None:
        decks._QUEUED_CACHE.pop("key", None)

    @staticmethod
    def _log() -> str:
        return "\n".join([
            "I 17:58:00.0000000 Finding Game With Deck:",
            "I 17:58:00.0000000 ### 战士套牌",
            "I 17:58:00.0000000 # Deck ID: 111",
            "I 17:58:00.0000000 AAECAZirBAbDgwfRwwf6xAek2QeR2wfY8AcM8dME0aYH5LIHy7YHksQH6MQH8MQH88QH9MQH+8QHifYHv4wIAAA=",
            "I 19:24:00.0000000 Starting Arena Game With Deck:",
            "I 19:24:00.0000000 ### ",
            "I 19:24:00.0000000 # Deck ID: 222",
            "I 19:24:00.0000000 AAECAZirBAbDgwfRwwf6xAek2QeR2wfY8AcM8dME0aYH5LIHy7YHksQH6MQH8MQH88QH9MQH+8QHifYHv4wIAAA=",
        ])

    def test_load_queued_arena_and_standard(self) -> None:
        class _Resolved:
            size = 30
            counts = {"CS2_029": 2}
            def __init__(self, cls: str) -> None:
                self.card_class = cls
            unknown = ()

        text = self._log()
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "Decks.log"
            p.write_text(text, encoding="utf-8")
            with mock.patch.object(decks.deckcode, "decode", return_value=object()), \
                 mock.patch.object(decks.deckcode, "resolve",
                                   side_effect=[_Resolved("WARRIOR"), _Resolved("ROGUE")]):
                out = decks.load_queued(cards.CardDB([]), path=p)
        self.assertEqual(len(out), 2)
        self.assertEqual([d.name for d in out], ["战士套牌", "竞技场·潜行者"])
        self.assertEqual([d.class_en for d in out], ["WARRIOR", "ROGUE"])
        self.assertEqual([d.deck_id for d in out], ["111", "222"])
        self.assertLess(out[0].queued_at, out[1].queued_at)

    def test_parse_text_skips_arena_but_keeps_standard_name(self) -> None:
        with mock.patch.object(decks.deckcode, "decode", return_value=object()), \
             mock.patch.object(decks.deckcode, "resolve", return_value=_Resolved()):
            out = decks.parse_text(self._log(), cards.CardDB([]))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].deck_id, "111")
        self.assertEqual(out[0].name, "战士套牌")


class BestMatchTest(unittest.TestCase):
    @staticmethod
    def _deck() -> decks.SavedDeck:
        return decks.SavedDeck(deck_id="1", name="d", code="", class_en="MAGE",
                               cards={"CS2_029": 2})

    def test_single_candidate_zero_hit_scores_zero(self) -> None:
        deck, score = decks.best_match([self._deck()], ["CS2_023"], "MAGE")
        self.assertIs(deck, None)
        self.assertEqual(score, 0.0)

    def test_single_candidate_one_hit_scores_one(self) -> None:
        candidate = self._deck()
        deck, score = decks.best_match([candidate], ["CS2_029"], "MAGE")
        self.assertIs(deck, candidate)
        self.assertEqual(score, 1.0)


class PickQueuedTest(unittest.TestCase):
    @staticmethod
    def _deck(ts: float) -> decks.SavedDeck:
        return decks.SavedDeck(deck_id="", name="", code="", class_en="MAGE",
                               cards={}, queued_at=ts)

    def test_pick_before_game(self) -> None:
        queued = [self._deck(100), self._deck(200)]  # 00:01:40 / 00:03:20
        picked = decks.pick_queued(queued, "00:02:30")  # 游戏 150 秒
        self.assertIs(picked, queued[0])

    def test_game_before_all_falls_back_to_last(self) -> None:
        queued = [self._deck(100), self._deck(200)]
        self.assertIs(decks.pick_queued(queued, "00:00:30"), queued[-1])

    def test_all_zero_timestamps_falls_back_to_last(self) -> None:
        queued = [self._deck(0), self._deck(0)]
        self.assertIs(decks.pick_queued(queued, "00:02:30"), queued[-1])

    def test_empty_returns_none(self) -> None:
        self.assertIsNone(decks.pick_queued([], "00:02:30"))


if __name__ == "__main__":
    unittest.main()
