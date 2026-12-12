"""牌库剩余明细倒推：按「离开牌库的区域变化」逐张记数，修同名牌/重复扣/换牌回库三个错。

走真实代码路径：直接构造实体后用 powerlog.Event 触发 TAG_CHANGE，
不 mock 计数逻辑。卡库用 cards.load()，不写 data/。
"""
from __future__ import annotations

import tempfile
import types
import unittest
from pathlib import Path

from hsai import cards, powerlog as pl, state
from hsai.advisor import Advisor

from tests.test_overlay_revamp import _Case, _label_text, _walk


class LeftDeckTrackingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def setUp(self) -> None:
        self.gs = state.GameState(self.db)
        self.gs.our_id, self.gs.opp_id = 1, 2
        self.cid = next(iter(self.db.by_id))

    def _card_in_deck(self, eid: int, controller: int = 1,
                      card_id: str | None = None) -> None:
        e = self.gs._entity(eid)
        e.card_id = card_id or self.cid
        e.controller = controller
        e.zone = state.ZONE_DECK
        e.tags[state.T_ZONE] = state.ZONE_DECK
        e.tags[state.T_CONTROLLER] = controller

    def _zone_event(self, eid: int, value: int) -> None:
        self.gs.apply(pl.Event("tag_change", {
            "tag": state.T_ZONE, "value": value, "entity": eid,
        }))

    def test_two_same_name_draws_counted_twice(self) -> None:
        # 两张同名牌各自 DECK→HAND：our_hand_ids 会去重成一个，这里必须记两次
        self._card_in_deck(10, card_id=self.cid)
        self._card_in_deck(11, card_id=self.cid)
        self._zone_event(10, state.ZONE_HAND)
        self._zone_event(11, state.ZONE_HAND)
        self.assertEqual(self.gs.our_left_deck[self.cid], 2)

    def test_mulligan_return_decrements_and_never_negative(self) -> None:
        self._card_in_deck(10)
        self._zone_event(10, state.ZONE_HAND)
        self.assertEqual(self.gs.our_left_deck[self.cid], 1)
        # 起手换回牌库
        self._zone_event(10, state.ZONE_DECK)
        self.assertEqual(self.gs.our_left_deck[self.cid], 0)
        # 重复/错序的回库事件也不能把计数打成负数
        self._zone_event(10, state.ZONE_DECK)
        self.assertEqual(self.gs.our_left_deck[self.cid], 0)

    def test_opponent_zone_change_ignored(self) -> None:
        self._card_in_deck(20, controller=2)
        self._zone_event(20, state.ZONE_HAND)
        self.assertEqual(sum(self.gs.our_left_deck.values()), 0)

    def test_sync_ref_back_to_deck_decrements(self) -> None:
        # 起手换回的牌常走 _sync_ref（引用行的 zone 是权威），这条路径也要减
        self._card_in_deck(30)
        self._zone_event(30, state.ZONE_HAND)
        self.assertEqual(self.gs.our_left_deck[self.cid], 1)
        self.gs._sync_ref({"id": 30, "zone": state.ZONE_DECK})
        self.assertEqual(self.gs.our_left_deck[self.cid], 0)

    def test_real_log_left_matches_deck_count(self) -> None:
        # 真实日志第二段 CREATE_GAME 之后：40 张卡组、第 1 回合真实牌库 36，
        # 离开牌库应只有 4 次；旧口径（漏 _sync_ref/_on_full_entity）会记 6 次。
        text = (Path(__file__).parent / "fixtures" / "real_client_excerpt.log").read_text(
            encoding="utf-8")
        events = pl.parse_text(text)
        starts = [i for i, ev in enumerate(events) if ev.kind == "create_game"]
        self.assertGreaterEqual(len(starts), 2)
        gs = state.GameState(self.db)
        gs.apply_many(events[starts[1]:])
        left = sum(gs.our_left_deck.values())
        deck_count = gs.snapshot()["our"]["deck_count"]
        self.assertEqual(left, 40 - deck_count)
        self.assertEqual(left, 4)


class DeckContextLeftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="hsai-left-deck-")
        self.addCleanup(tmp.cleanup)
        self.adv = Advisor(self.db, meta_path=Path(tmp.name) / "meta")
        self.cid = next(iter(self.db.by_id))
        # 已知卡组：两张同名牌；绕开自动识别的卡组，固定口径
        self.adv._auto_deck = None
        self.adv._deck_manual = True
        self.adv.our_deck = [self.cid, self.cid]

    def test_uses_left_deck_when_present(self) -> None:
        gs = state.GameState(self.db)
        gs.our_left_deck[self.cid] = 2
        # 故意让老口径只算到 1 张：若没优先用 our_left_deck，remaining 会剩 1
        gs.our_hand_ids = [self.cid]
        gs.our_played = []
        self.assertEqual(self.adv._deck_context(gs)["left"], 0)

    def test_falls_back_when_attribute_missing(self) -> None:
        st = types.SimpleNamespace(our_hand_ids=[self.cid, self.cid], our_played=[])
        self.assertEqual(self.adv._deck_context(st)["left"], 0)


class DeckLeftUiTest(_Case):
    def _texts(self, deck: dict) -> list[str]:
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render_deck(deck)
        return [_label_text(w) for w in _walk(self.ov.body)]

    def test_empty_details_with_left_shows_unidentified_hint(self) -> None:
        texts = self._texts({"cards": [], "left": 3})
        self.assertTrue(any("还有 3 张未识别" in t for t in texts), texts)
        self.assertFalse(any("牌库已空" in t for t in texts), texts)

    def test_empty_details_with_zero_left_shows_empty(self) -> None:
        texts = self._texts({"cards": [], "left": 0})
        self.assertTrue(any("牌库已空" in t for t in texts), texts)
        self.assertFalse(any("未识别" in t for t in texts), texts)


if __name__ == "__main__":
    unittest.main()
