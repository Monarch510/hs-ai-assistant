"""复盘数据修复：留牌快照补名 + our_class 投票兜底。"""

import unittest
from types import SimpleNamespace

from hsai import advisor


class _FakeCards:
    """够 _backfill_mulligan / _class_from_seen 用的最小卡库。"""

    def __init__(self, by_id):
        self.by_id = by_id

    def get(self, cid):
        return self.by_id.get(cid)


class BackfillMulliganTest(unittest.TestCase):
    def setUp(self):
        self.cards = _FakeCards({
            "CAP_805": SimpleNamespace(name="灵质处决"),
            "OTHER_1": SimpleNamespace(name="另一张牌"),
        })

    def test_fills_name_from_hand_view(self):
        mull = {
            "hand": [
                {"id": "OTHER_1", "name": "另一张牌", "eid": 3},
                {"id": None, "name": None, "eid": 7},
            ],
            "kept": [
                {"id": None, "name": None, "eid": 7},
            ],
        }
        hand_views = [
            {"id": "OTHER_1", "entity_id": 3},
            {"id": "CAP_805", "entity_id": 7},
        ]
        out = advisor._backfill_mulligan(mull, hand_views, self.cards)
        self.assertEqual(out["hand"][1]["id"], "CAP_805")
        self.assertEqual(out["hand"][1]["name"], "灵质处决")
        self.assertEqual(out["kept"][0]["id"], "CAP_805")
        self.assertEqual(out["kept"][0]["name"], "灵质处决")

    def test_unmatched_stays_none(self):
        mull = {"hand": [{"id": None, "name": None, "eid": 99}]}
        out = advisor._backfill_mulligan(mull, [{"id": "CAP_805", "entity_id": 7}], self.cards)
        self.assertIsNone(out["hand"][0]["id"])
        self.assertIsNone(out["hand"][0]["name"])


class FillMulliganFromAdviceTest(unittest.TestCase):
    def setUp(self):
        self.cards = _FakeCards({
            "TLC_602": SimpleNamespace(name="走进失落之城"),
            "TLC_817": SimpleNamespace(name="寻求平衡"),
            "BE_221": SimpleNamespace(name="其他牌"),
        })

    def test_fills_blank_from_advice(self):
        mull = {
            "hand": [
                {"id": "TLC_602", "name": "走进失落之城", "eid": 3},
                {"id": None, "name": None, "eid": 4},
                {"id": "BE_221", "name": "其他牌", "eid": 5},
            ],
            "advice": [
                {"id": "TLC_602"}, {"id": "TLC_817"}, {"id": "BE_221"},
            ],
        }
        advisor._fill_mulligan_from_advice(mull, self.cards)
        self.assertEqual(mull["hand"][1]["id"], "TLC_817")
        self.assertEqual(mull["hand"][1]["name"], "寻求平衡")

    def test_no_fill_when_spare_count_mismatch(self):
        mull = {
            "hand": [{"id": None, "name": None, "eid": 4}],
            "advice": [],
        }
        advisor._fill_mulligan_from_advice(mull, self.cards)
        self.assertIsNone(mull["hand"][0]["id"])
        self.assertIsNone(mull["hand"][0]["name"])


class ClassFromSeenTest(unittest.TestCase):
    def setUp(self):
        self.cards = _FakeCards({
            "CORE_CS2_004": SimpleNamespace(card_class="PRIEST"),
            "BE_013": SimpleNamespace(card_class="NEUTRAL"),
            "TLC_817": SimpleNamespace(card_class="PRIEST"),
        })

    def test_votes_by_class(self):
        st = SimpleNamespace(
            our_hand_ids=["CORE_CS2_004", "BE_013"],
            our_played=["TLC_817"],
            our_deck_ids=[],
        )
        self.assertEqual(advisor._class_from_seen(st, self.cards), "PRIEST")

    def test_no_class_returns_empty(self):
        st = SimpleNamespace(our_hand_ids=["BE_013"], our_played=[], our_deck_ids=[])
        self.assertEqual(advisor._class_from_seen(st, self.cards), "")


class PlayableCountTest(unittest.TestCase):
    def test_coin_is_not_playable(self) -> None:
        from hsai.advisor import _count_playable
        hand = [{"name": "幸运币", "cost": 0}, {"name": "末日使者之杖", "cost": 3}]
        self.assertEqual(_count_playable(hand, 2), 0)

    def test_affordable_card_is_playable(self) -> None:
        from hsai.advisor import _count_playable
        hand = [{"name": "感染吐息", "cost": 2}, {"name": "麦迪文的胜利", "cost": 5}]
        self.assertEqual(_count_playable(hand, 2), 1)

    def test_pure_cost_reduction_spell_is_not_playable(self) -> None:
        """伺机待发只给下一张铺路，打出去等于空过，不该算「有可打的牌」。"""
        from hsai import cards
        from hsai.advisor import _count_playable
        db = cards.load()
        hand = [{"name": "伺机待发", "cost": 0}, {"name": "暮光祭礼", "cost": 2}]
        self.assertEqual(_count_playable(hand, 2, db), 1)


if __name__ == "__main__":
    unittest.main()
