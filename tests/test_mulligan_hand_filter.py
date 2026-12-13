"""留牌窗不要漏掉 id 像衍生牌的真卡。"""

from __future__ import annotations

import unittest

from hsai.advisor import _mulligan_hand
from hsai.cards import Card, CardDB


class MulliganHandFilterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = CardDB([
            Card(id="TIME_850t1", name="血斗士瓦莉拉", type="MINION", collectible=True),
            Card(id="BE_561", name="起源熔炉", type="SPELL", collectible=True),
            Card(id="X_COIN", name="幸运币", type="SPELL", collectible=True),
            Card(id="X_TOKEN", name="衍生鬼", type="MINION", collectible=False),
        ])

    def test_token_suffix_collectible_card_is_kept(self) -> None:
        got = _mulligan_hand(self.db, [
            {"id": "TIME_850t1"}, {"id": "BE_561"}, {"id": "X_COIN"}, {"id": "X_TOKEN"},
        ])
        self.assertEqual([c.name for c in got], ["血斗士瓦莉拉", "起源熔炉"])

    def test_unknown_and_blank_ids_are_dropped(self) -> None:
        self.assertEqual(_mulligan_hand(self.db, [{"id": ""}, {"id": "NOT_A_CARD"}]), [])


if __name__ == "__main__":
    unittest.main()
