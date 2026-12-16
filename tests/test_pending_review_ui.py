"""复盘窗里的「待补牌」一行 + 「去 DSH 处理」按钮。

按钮只在点了才动作，且不碰解析规则：清单进剪贴板 + 显示粘贴提醒。
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from tkinter import TclError
from unittest import mock

from hsai import cards, effects_pending
from hsai.state import GameState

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
        # 「神秘法术」是可解析的（造成$3点伤害），prune=True 会清掉它 → 一行都不显示
        self.ov._render_last_review()
        self.assertFalse(any("张牌的效果引擎认不出" in t for t in _texts(self.ov.body)),
                         _texts(self.ov.body))
        # 且 pending 文件本身被精简了
        self.assertEqual(effects_pending.load_pending(self.pending), [])

    def test_unparseable_card_still_shows(self) -> None:
        """不可解析的牌还在清单里，UI 照常提示有几张。"""
        self.pending.write_text(
            json.dumps({"name": "查无此牌", "id": "T_X", "cost": None,
                        "type": "SPELL", "text": ""}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        self.ov._render_last_review()
        self.assertTrue(any("1 张牌的效果引擎认不出" in t for t in _texts(self.ov.body)),
                        _texts(self.ov.body))

    def test_no_line_when_nothing_pending(self) -> None:
        self.pending.write_text("", encoding="utf-8")
        self.ov._render_last_review()
        self.assertFalse(any("认不出" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

    def _unparseable_card(self) -> list[dict]:
        self.pending.write_text(
            json.dumps({"name": "查无此牌", "id": "T_X", "cost": None,
                        "type": "SPELL", "text": ""}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        return effects_pending.load_pending(self.pending)

    def test_click_copies_prompt_and_shows_notice(self) -> None:
        # 用一张 db 没有 + text 不可解析的牌，prune=True 才会保留
        rows = self._unparseable_card()
        self.ov._render_last_review()
        self.assertTrue(any(_label_text(w) == "去 DSH 处理" for w in _walk(self.ov.body)),
                        "复盘里应有「去 DSH 处理」")

        # 点按钮 = 复制 prompt，不自动开会话
        with mock.patch.object(self.ov.root, "clipboard_clear") as cleared, \
             mock.patch.object(self.ov.root, "clipboard_append") as appended:
            self.ov._copy_dsh_prompt(rows)
        self.assertTrue(cleared.called)
        self.assertIn("查无此牌", appended.call_args.args[0])
        self.assertIn("【任务】", appended.call_args.args[0])
        self.assertTrue(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

    def test_copy_failure_shows_notice(self) -> None:
        rows = self._unparseable_card()
        self.ov._render_last_review()
        self.ov.root.clipboard_append = mock.Mock(side_effect=TclError("no clipboard"))
        self.ov._copy_dsh_prompt(rows)
        self.assertTrue(any("复制失败" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

    def test_new_game_clears_copy_notice(self) -> None:
        """上局的「已复制」提示不能带进新一局。"""
        rows = self._unparseable_card()
        self.ov._render_last_review()
        with mock.patch.object(self.ov.root, "clipboard_clear"), \
             mock.patch.object(self.ov.root, "clipboard_append"):
            self.ov._copy_dsh_prompt(rows)
        self.assertTrue(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

        self.ov._reset_for_new_game()
        self.assertEqual(self.ov._pending_notice, "")
        self.ov._last_review = {"result": "win", "turns": 3, "findings": [], "issues": []}
        self.ov._render_last_review()
        self.assertFalse(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

    def test_notice_survives_while_content_unchanged(self) -> None:
        """复制后提示出现；内容没变时再渲染一次，提示还在。"""
        rows = self._unparseable_card()
        self.ov._render_last_review()
        with mock.patch.object(self.ov.root, "clipboard_clear"), \
             mock.patch.object(self.ov.root, "clipboard_append"):
            self.ov._copy_dsh_prompt(rows)
        self.assertTrue(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))
        self.ov._render_last_review()
        self.assertTrue(any("Ctrl+V" in t for t in _texts(self.ov.body)),
                        "内容没变不该把提示清掉")

    def test_notice_clears_when_pending_content_changes(self) -> None:
        """待补清单换了一批，刚才那条「已复制…」描述的不是这份内容，必须消失。"""
        rows = self._unparseable_card()
        self.ov._render_last_review()
        with mock.patch.object(self.ov.root, "clipboard_clear"), \
             mock.patch.object(self.ov.root, "clipboard_append"):
            self.ov._copy_dsh_prompt(rows)
        self.assertTrue(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))
        self.pending.write_text(
            json.dumps({"name": "另一张怪牌", "id": "T_Y", "cost": None,
                        "type": "SPELL", "text": ""}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        self.ov._render_last_review()
        self.assertFalse(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

    def test_new_game_clears_stale_copy_notice(self) -> None:
        """两局待补清单相同时指纹一样，第二局首次绘制不能带上一局的「已复制…」。"""
        rows = self._unparseable_card()
        self.ov._render_last_review()
        with mock.patch.object(self.ov.root, "clipboard_clear"), \
             mock.patch.object(self.ov.root, "clipboard_append"):
            self.ov._copy_dsh_prompt(rows)
        self.assertTrue(any("Ctrl+V" in t for t in _texts(self.ov.body)), _texts(self.ov.body))

        # 换局：清单不变 → 指纹不变，只能靠每局重置把提示清掉
        snap = {"phase": "idle", "turn": 1, "actions": []}
        with mock.patch.object(self.ov.advisor, "snapshot", return_value=snap), \
             mock.patch.object(self.ov, "_sync_bar"), \
             mock.patch.object(self.ov, "_render_collapsed"):
            self.ov._update(GameState(self.db))
        self.ov._last_review = {"result": "win", "turns": 5, "findings": [], "issues": []}
        self.ov._render_last_review()
        self.assertFalse(any("Ctrl+V" in t for t in _texts(self.ov.body)),
                         "第二局首次绘制不该显示上一局的复制提示")

    def test_review_material_alone_still_shows_button(self) -> None:
        """没有待补牌，但有一局复盘 → 仍能去 DSH 让它写复盘。"""
        self.pending.write_text("", encoding="utf-8")
        self.ov._render_last_review()
        self.assertTrue(any(_label_text(w) == "去 DSH 处理" for w in _walk(self.ov.body)))

        with mock.patch.object(self.ov.root, "clipboard_clear"), \
             mock.patch.object(self.ov.root, "clipboard_append") as appended:
            self.ov._copy_dsh_prompt([])
        prompt = appended.call_args.args[0]
        self.assertIn("【素材一】本局事实", prompt)
        self.assertIn("5 回合", prompt)
        self.assertNotIn("【素材三】", prompt)

    def test_copy_reloads_effect_table(self) -> None:
        from hsai import model
        old = model._EFFECT_TABLE
        model._EFFECT_TABLE = {"keywords": {}, "patterns": []}
        try:
            self.ov._copy_dsh_prompt([])
            self.assertTrue(model.effect_table().get("patterns"))
        finally:
            model._EFFECT_TABLE = old

    def test_no_code_references_deleted_dsh_bridge(self) -> None:
        # 自动开 DSH 会话的模块已删（按钮改成只复制工作单），防止它被重新引回 hsai/。
        hsai_dir = Path(__file__).resolve().parent.parent / "hsai"
        offenders = [p.name for p in sorted(hsai_dir.rglob("*.py"))
                     if "dsh_bridge" in p.read_text(encoding="utf-8", errors="replace")]
        self.assertEqual(offenders, [])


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
