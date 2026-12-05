"""复盘窗里的「待补牌」一行 + 「去 DSH 处理」按钮。

按钮只在点了才动作，且不碰解析规则：清单进剪贴板、起 DSH 窗口。
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai import cards, effects_pending

from tests._ui_support import prepare

prepare()

import hsai.ui as ui_mod        # noqa: E402
from hsai.ui import Overlay     # noqa: E402
from tests.test_overlay_revamp import _label_text, _walk  # noqa: E402


def _texts(widget) -> list[str]:
    return [_label_text(w) for w in _walk(widget) if _label_text(w)]


class PendingLineTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.mkdtemp(prefix="_test-pending-ui-")
        self.addCleanup(shutil.rmtree, tmp, True)
        root = Path(tmp)
        self.pending = root / "effects_pending.jsonl"
        self.pending.write_text(
            json.dumps({"name": "神秘法术", "id": "T_ONE", "cost": 3,
                        "type": "SPELL", "text": "造成$3点伤害。"},
                       ensure_ascii=False) + "\n", encoding="utf-8")
        patches = [
            mock.patch.object(ui_mod, "STATE_PATH", root / "window.json"),
            mock.patch.object(ui_mod, "LAST_REVIEW_JSON", root / "last_review.json"),
            mock.patch.object(ui_mod, "EFFECTS_PENDING_JSONL", self.pending),
            mock.patch.object(ui_mod, "ADVICE_FEEDBACK_JSONL", root / "fb.jsonl"),
            mock.patch.object(ui_mod, "ADVICE_LOG_JSONL", root / "adv.jsonl"),
            mock.patch.object(ui_mod.logutil, "log"),
            mock.patch.object(ui_mod.ai_mod, "is_ready", return_value=False),
        ]
        for p in patches:
            p.start()
        self.addCleanup(lambda: [q.stop() for q in patches])
        self.db = cards.CardDB([])
        self.ov = Overlay(self.db, demo=True)
        self.addCleanup(lambda: self.ov.quit())
        self.ov._last_review = {"result": "win", "turns": 5, "findings": [], "issues": []}

    def test_counts_pending_cards(self) -> None:
        self.ov._render_last_review()
        self.assertTrue(any("1 张牌的效果引擎认不出" in t for t in _texts(self.ov.body)),
                        _texts(self.ov.body))

    def test_no_line_when_nothing_pending(self) -> None:
        self.pending.write_text("", encoding="utf-8")
        self.ov._render_last_review()
        self.assertFalse(any("认不出" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

    def test_click_copies_list_and_launches_dsh(self) -> None:
        self.ov._render_last_review()
        buttons = [w for w in _walk(self.ov.body) if _label_text(w) == "去 DSH 处理"]
        self.assertTrue(buttons, "复盘里应有「去 DSH 处理」")
        rows = effects_pending.load_pending(self.pending)
        with mock.patch("hsai.dsh_bridge.copy_to_clipboard", return_value=True) as copied, \
                mock.patch("hsai.dsh_bridge.launch", return_value=(True, "已启动")) as launched:
            self.ov._open_dsh_for_pending(rows)
        self.assertTrue(copied.called)
        prompt = copied.call_args[0][1]
        self.assertIn("神秘法术", prompt)
        self.assertTrue(launched.called)


class FinishGameWritesPendingTest(unittest.TestCase):
    """局末认不出的牌要落进待补清单，且不改 effects.json。"""

    def setUp(self) -> None:
        tmp = tempfile.mkdtemp(prefix="_test-pending-finish-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.path = Path(tmp) / "effects_pending.jsonl"
        self.db = cards.CardDB([cards.Card(id="T_ONE", name="神秘法术", cost=3,
                                           type="SPELL", text="造成$3点伤害。")])
        self.adv = ui_mod.Advisor(self.db) if hasattr(ui_mod, "Advisor") else None
        from hsai.advisor import Advisor
        self.adv = Advisor(self.db)
        self.adv.pending_path = self.path
        self.adv._record_result = lambda *a, **k: None          # type: ignore[method-assign]
        from hsai import review as review_mod
        p = mock.patch.object(review_mod, "append_game", lambda rec, path=None: None)
        p.start()
        self.addCleanup(p.stop)
        p2 = mock.patch("hsai.advisor.LAST_REVIEW_JSON", Path(tmp) / "lr.json")
        p2.start()
        self.addCleanup(p2.stop)

    def test_unmodelled_names_land_in_pending_file(self) -> None:
        from types import SimpleNamespace
        side = SimpleNamespace(health=5, armor=0, mana=0, hand=[], hand_count=0,
                               class_en="MAGE", board=[])
        st = SimpleNamespace(winner=1, our_id=1, turn=9, phase="game_over",
                             game_over=True, unmodelled=["神秘法术"],
                             _create_ts="x",
                             effective_turn_owner=lambda: 1,
                             sides=lambda: (side, side))
        self.adv._turn_rec = None
        self.adv._game_turns = [{"turn": 9, "lethal_available": False}]
        self.adv._finish_game(st, won=True)
        rows = effects_pending.load_pending(self.path)
        self.assertEqual([r["name"] for r in rows], ["神秘法术"])
        self.assertEqual(rows[0]["id"], "T_ONE")

    def test_second_finish_does_not_duplicate(self) -> None:
        from types import SimpleNamespace
        side = SimpleNamespace(health=5, armor=0, mana=0, hand=[], hand_count=0,
                               class_en="MAGE", board=[])
        st = SimpleNamespace(winner=1, our_id=1, turn=9, phase="game_over",
                             game_over=True, unmodelled=["神秘法术"],
                             _create_ts="x",
                             effective_turn_owner=lambda: 1,
                             sides=lambda: (side, side))
        for _ in range(2):
            self.adv._turn_rec = None
            self.adv._game_turns = [{"turn": 9, "lethal_available": False}]
            self.adv._finish_game(st, won=True)
        self.assertEqual(len(effects_pending.load_pending(self.path)), 1)


if __name__ == "__main__":
    unittest.main()
