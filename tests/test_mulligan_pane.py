"""留牌建议独立窗：起手时摆在屏幕中间偏下，可拖动、位置单独落盘。

只验能自动验的：多了一扇 mull 窗、标题不撞单实例互斥用的主窗名、
默认落在屏幕中间偏下、几何宽度用自己的 mull_width、拖动只动它、
位置单独 roundtrip、留牌内容画在它里面且左窗不再画、不出牌不重建。
像素/真机手感不测。
"""

from __future__ import annotations

import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from hsai import cards

from tests._ui_support import prepare, widget_texts as _texts

prepare()

import hsai.ui as ui_mod        # noqa: E402
from hsai.ui import Overlay     # noqa: E402
from hsai.ui_theme import LAYOUT_VERSION, MULL_WIDTH  # noqa: E402


class _Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="hsai-mull-")
        self.addCleanup(tmp.cleanup)
        self.state_path = Path(tmp.name) / "window.json"
        patches = [
            mock.patch.object(ui_mod, "STATE_PATH", self.state_path),
            mock.patch.object(ui_mod, "ADVICE_LOG_JSONL", Path(tmp.name) / "advice.jsonl"),
            mock.patch.object(ui_mod.logutil, "log"),
            mock.patch.object(ui_mod.ai_mod, "is_ready", return_value=False),
        ]
        for p in patches:
            p.start()
        self.addCleanup(lambda: [q.stop() for q in patches])
        self.ov = Overlay(self.db, demo=True)
        self.ov._tick = lambda: None
        self.ov._maybe_ai = lambda *a, **k: None
        self.ov._update = lambda *a, **k: None
        self.addCleanup(lambda: self.ov.quit())

    @staticmethod
    def _snap(phase: str = "mulligan", advice: list | None = None) -> dict:
        return {
            "phase": phase, "turn": 1, "is_our_turn": True, "turn_known": True,
            "turn_ending": False, "our": {"mana": 3}, "opp": {"class_cn": "法师"},
            "warning": "", "advice": {}, "mulligan": {"advice": advice or []},
            "choice": {}, "cthun": {}, "passive": {}, "deck": {},
            "prediction": {}, "demo": True,
        }

    @staticmethod
    def _advice() -> list[dict]:
        return [{"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80,
                 "reason": "低费法术留着"}]

    def _drag(self, key: str, to_x: int, to_y: int) -> None:
        win = self.ov._panes[key]["win"]
        widget = self.ov._panes[key]["body"]
        self.ov._drag_start(types.SimpleNamespace(widget=widget, x_root=win.winfo_x(), y_root=win.winfo_y()))
        self.ov._drag_move(types.SimpleNamespace(x_root=to_x, y_root=to_y))
        self.ov._drag_end(types.SimpleNamespace())


class PaneStructureTest(_Case):
    def test_deck_and_mull_panes_exist(self) -> None:
        self.assertEqual(set(self.ov._panes), {"deck", "mull"})

    def test_mull_title_does_not_collide_with_single_instance_name(self) -> None:
        win = self.ov._panes["mull"]["win"]
        self.assertIsNot(win, self.ov.root)
        self.assertNotEqual(win.title(), "炉石 AI 助手")
        self.assertEqual(win.title(), "炉石 AI · 留牌建议")

    def test_mull_pane_has_its_own_body(self) -> None:
        self.assertIsNot(self.ov._panes["mull"]["body"], self.ov.body)
        self.assertIsNot(self.ov._panes["mull"]["body"], self.ov._panes["deck"]["body"])

    def test_mull_pane_default_is_center_bottom(self) -> None:
        sw = self.ov.root.winfo_screenwidth()
        sh = self.ov.root.winfo_screenheight()
        x, y = self.ov._panes["mull"]["pos"]
        self.assertAlmostEqual(x, int(sw * 0.40), delta=2)
        self.assertAlmostEqual(y, int(sh * 0.57), delta=2)

    def test_mull_geometry_uses_its_own_width(self) -> None:
        self.assertEqual(self.ov.mull_width, MULL_WIDTH)
        self.ov._last_pane_geom = None
        self.ov._fit_pane("mull")
        self.assertEqual(self.ov._last_mull_geom[0], MULL_WIDTH)


class DragTest(_Case):
    def test_dragging_mull_moves_only_mull(self) -> None:
        left_before = list(self.ov.pos)
        deck_before = list(self.ov._panes["deck"]["pos"])
        self._drag("mull", 500, 500)
        self.assertNotEqual(list(self.ov._panes["mull"]["pos"]), self._mull_start())
        self.assertEqual(list(self.ov.pos), left_before)
        self.assertEqual(list(self.ov._panes["deck"]["pos"]), deck_before)

    def _mull_start(self) -> list[int]:
        sw = self.ov.root.winfo_screenwidth()
        sh = self.ov.root.winfo_screenheight()
        return [int(sw * 0.40), int(sh * 0.57)]


class PersistTest(_Case):
    def test_mull_position_roundtrip(self) -> None:
        self.ov._panes["mull"]["pos"] = [111, 222]
        self.ov._persist()
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(data["layout"], LAYOUT_VERSION)
        self.assertEqual((data["mull_x"], data["mull_y"]), (111, 222))
        self.assertNotIn("mid_x", data)
        self.assertNotIn("mid_y", data)

    def test_old_layout_resets_mull_position(self) -> None:
        self.state_path.write_text(json.dumps({
            "layout": LAYOUT_VERSION - 1, "mull_x": 5, "mull_y": 6,
        }), encoding="utf-8")
        ov = Overlay(self.db, demo=True)
        try:
            sw = ov.root.winfo_screenwidth()
            sh = ov.root.winfo_screenheight()
            self.assertEqual(list(ov._panes["mull"]["pos"]), [int(sw * 0.40), int(sh * 0.57)])
        finally:
            ov.quit()


class RenderTest(_Case):
    def test_mulligan_advice_goes_to_pane_not_left_body(self) -> None:
        self.ov._render(self._snap(advice=self._advice()))
        pane_texts = _texts(self.ov._panes["mull"]["body"])
        self.assertTrue(any("寒冰箭" in t for t in pane_texts))
        # 窗顶那行标题就是「炉石 AI · 留牌建议」，body 里不再重复一个同名区块
        self.assertTrue(any("留牌建议" in t for t in _texts(self.ov._panes["mull"]["top"])))
        left_texts = _texts(self.ov.body)
        self.assertFalse(any("留牌建议" in t for t in left_texts))
        self.assertFalse(any("寒冰箭" in t for t in left_texts))

    def test_non_mulligan_phase_hides_pane(self) -> None:
        self.ov._render(self._snap(advice=self._advice()))
        self.assertTrue(self.ov._mull_needed)
        self.ov._render(self._snap(phase="playing", advice=[]))
        self.assertFalse(self.ov._mull_needed)
        self.assertFalse(self.ov._panes["mull"]["win"].winfo_ismapped())

    def test_playing_phase_fallback_advice_still_shows_pane(self) -> None:
        # 有些客户端留牌阶段不给 cardId，等揭示手牌时已进对局，advisor 会补一次
        # 留牌建议（phase=playing 但 mulligan.advice 非空）。这种兜底也得弹窗，
        # 否则真实对局里根本看不到留牌建议。
        self.ov._render(self._snap(phase="playing", advice=self._advice()))
        self.assertTrue(self.ov._mull_needed)
        pane_texts = _texts(self.ov._panes["mull"]["body"])
        self.assertTrue(any("寒冰箭" in t for t in pane_texts))

    def test_play_that_does_not_change_advice_keeps_pane_widgets(self) -> None:
        snap = self._snap(advice=self._advice())
        self.ov._render(snap)
        before = list(self.ov._panes["mull"]["body"].winfo_children())
        self.assertTrue(before)
        snap2 = self._snap(advice=self._advice())
        snap2["our"]["mana"] = 10
        self.ov._render(snap2)
        after = list(self.ov._panes["mull"]["body"].winfo_children())
        self.assertEqual(len(after), len(before))
        self.assertTrue(all(a is b for a, b in zip(before, after)))


class CardVerdictTest(_Case):
    """每张牌卡正下方只有自己的那一个结论：留 或 换，不把两个选项摆一起。"""

    def test_verdict_and_reason_are_separate_lines(self) -> None:
        advice = [
            {"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80, "reason": "低费法术留着"},
            {"action": "swap", "name": "火球术", "cost": 4, "score": 20, "reason": "太贵换掉"},
        ]
        self.ov._render(self._snap(advice=advice))
        texts = _texts(self.ov._panes["mull"]["body"])
        self.assertIn("寒冰箭", texts)
        self.assertIn("火球术", texts)
        self.assertIn("低费法术留着", texts)
        self.assertIn("太贵换掉", texts)
        self.assertFalse(any(" · " in t for t in texts))

    def test_keep_card_shows_only_keep(self) -> None:
        advice = [{"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80}]
        self.ov._render(self._snap(advice=advice))
        texts = _texts(self.ov._panes["mull"]["body"])
        # 每张牌只给一个结论：留的那张不该同时挂着「换」
        self.assertIn("留", texts)
        self.assertNotIn("换", texts)

    def test_swap_card_shows_only_swap(self) -> None:
        advice = [{"action": "swap", "name": "火球术", "cost": 4, "score": 20}]
        self.ov._render(self._snap(advice=advice))
        texts = _texts(self.ov._panes["mull"]["body"])
        self.assertIn("换", texts)
        self.assertNotIn("留", texts)

    def test_one_verdict_control_per_card(self) -> None:
        advice = [
            {"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80},
            {"action": "swap", "name": "火球术", "cost": 4, "score": 20},
        ]
        self.ov._render(self._snap(advice=advice))
        rows = _labelled(self.ov._panes["mull"]["body"])
        verdicts = [t for t, _fg in rows if t in ("留", "换")]
        self.assertEqual(verdicts, ["留", "换"], "两张牌各一个结论，别每张都摆两个")

    def test_verdict_carries_colour(self) -> None:
        advice = [
            {"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80},
            {"action": "swap", "name": "火球术", "cost": 4, "score": 20},
        ]
        self.ov._render(self._snap(advice=advice))
        rows = dict(_labelled(self.ov._panes["mull"]["body"]))
        self.assertNotEqual(rows.get("留"), rows.get("换"), "留和换要用不同颜色")

    def test_verdict_without_reason_is_still_one_line(self) -> None:
        advice = [{"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80}]
        self.ov._render(self._snap(advice=advice))
        texts = _texts(self.ov._panes["mull"]["body"])
        self.assertIn("留", texts)
        self.assertIn("寒冰箭", texts)

    def test_collapsed_section_does_not_hide_mulligan_advice(self) -> None:
        # 独立窗的标题已经写着「留牌建议」，里面再套一个可折叠同名区块，
        # 一旦 window.json 里存过折叠状态，牌卡就全被藏起来（真实踩过）。
        self.ov._collapsed.add("留牌建议")
        self.ov._render(self._snap(advice=self._advice()))
        texts = _texts(self.ov._panes["mull"]["body"])
        self.assertIn("寒冰箭", texts)
        self.assertIn("留", texts)



def _labelled(widget) -> list[tuple[str, str]]:
    """收齐控件树里 Label 的 (文本, 前景色)，替身和真 tkinter 都要能用。"""
    out: list[tuple[str, str]] = []
    for child in widget.winfo_children():
        opts = getattr(child, "_opts", None)
        text = opts.get("text") if isinstance(opts, dict) else None
        fg = opts.get("fg") if isinstance(opts, dict) else None
        if not isinstance(text, str):
            try:
                text = child.cget("text")
            except Exception:
                text = None
        if not isinstance(fg, str):
            try:
                fg = str(child.cget("fg"))
            except Exception:
                fg = ""
        if isinstance(text, str) and text.strip():
            out.append((text, fg))
        out.extend(_labelled(child))
    return out



if __name__ == "__main__":
    unittest.main()
