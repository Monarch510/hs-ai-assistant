"""卡组一句话打法概要：卡组文件的 summary 进快照、进牌库窗。"""
from __future__ import annotations

import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from hsai import cards, decks
from hsai.advisor import Advisor

from tests.test_overlay_revamp import _Case, _label_text, _walk


class DeckSummaryAdvisorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _advisor_with_deck_file(self, payload: dict) -> tuple[Advisor, types.SimpleNamespace]:
        tmp = tempfile.TemporaryDirectory(prefix="hsai-summary-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "decks"
        ids = [c.id for c in list(self.db.by_id.values())[:3]]
        payload = {**payload, "name": payload.get("name") or "概要卡组",
                   "class": "法师", "cards": ids}
        with mock.patch.object(decks, "DECKS_DIR", root), \
                mock.patch.object(decks, "OUR_DECK_JSON", Path(tmp.name) / "legacy.json"), \
                mock.patch.object(decks, "load_queued", return_value=[]):
            decks.write_deck(decks.SavedDeck(
                deck_id="mine_" + payload["name"], code="", name=payload["name"],
                class_en="MAGE", cards={cid: 1 for cid in ids},
                summary=payload.get("summary", ""), source="mine",
            ), root)
            adv = Advisor(self.db, meta_path=Path(tmp.name) / "meta")
        st = types.SimpleNamespace(our_hand_ids=[], our_played=[])
        return adv, st

    def test_deck_context_carries_summary(self) -> None:
        text = "快攻铺场，靠低费随从抢血"
        adv, st = self._advisor_with_deck_file({"summary": text})
        self.assertEqual(adv.deck_summary, text, "_reload_deck 要把概要读进来")
        self.assertEqual(adv._deck_context(st)["summary"], text)

    def test_no_summary_keeps_old_shape(self) -> None:
        adv, st = self._advisor_with_deck_file({"name": "没写概要的卡组"})
        d = adv._deck_context(st)
        self.assertNotIn("summary", d, "没有概要就别往老快照里塞空键")


class DeckSummaryUiTest(_Case):
    def _render_with_summary(self, summary: str | None) -> list[str]:
        cid = next(iter(self.db.by_id))
        deck = {"cards": [{"id": cid, "name": "测试牌", "cost": 1,
                           "count": 1, "type_cn": "随从"}], "left": 20}
        if summary is not None:
            deck["summary"] = summary
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render_deck(deck)
        return [_label_text(w) for w in _walk(self.ov.body)]

    def test_deck_pane_shows_summary_line(self) -> None:
        texts = self._render_with_summary("快攻铺场")
        self.assertTrue(any(t.startswith("打法：") and "快攻铺场" in t for t in texts),
                        "牌库窗标题下要有打法概要")

    def test_deck_pane_omits_summary_line_when_absent(self) -> None:
        texts = self._render_with_summary(None)
        self.assertFalse(any(t.startswith("打法：") for t in texts),
                         "没配概要就别多画一行")

    def test_signature_tracks_summary(self) -> None:
        # 只有概要变了也得重画右窗，否则用户写了概要后要重开界面才看得到
        deck = {"cards": [], "left": 20}
        base = self.ov._deck_sig(deck)
        self.assertNotEqual(base, self.ov._deck_sig({**deck, "summary": "快攻铺场"}))


if __name__ == "__main__":
    unittest.main()
