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


if __name__ == "__main__":
    unittest.main()
