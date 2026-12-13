"""留牌建议独立小窗：一张起手牌一扇窗，横着排一行贴在牌底。

只验能自动验的：多了四扇 mull 窗、标题不撞单实例互斥用的主窗名、
默认落在牌底并横向排开、每扇几何宽度用自己的 mull_width、
拖动只动它自己、位置按窗各自 roundtrip、留牌窗里只有「留/换 + 理由」一行、
左窗不再画、离开留牌阶段自动收起、不出牌不重建。像素/真机手感不测。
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
from hsai.ui_theme import (LAYOUT_VERSION, MULL_BOX_H, MULL_BOX_W, MULL_CENTER_X,  # noqa: E402
                           MULL_CENTER_Y, MULL_COUNT, MULL_LAYOUT_VERSION)

_MULL_KEYS = {f"mull{i}" for i in range(MULL_COUNT)}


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
    def _advice(n: int = 1) -> list[dict]:
        names = ["寒冰箭", "火球术", "森金持盾卫士", "暴风雪"]
        out = []
        for i in range(n):
            keep = i % 2 == 0
            out.append({"action": "keep" if keep else "swap", "name": names[i],
                        "cost": i + 1, "score": 80 - i * 20,
                        "reason": "低费法术留着" if keep else "太贵换掉"})
        return out

    def _pane(self, key: str) -> dict:
        return self.ov._panes[key]

    def _drag(self, key: str, to_x: int, to_y: int) -> None:
        win = self._pane(key)["win"]
        widget = self._pane(key)["body"]
        self.ov._drag_start(types.SimpleNamespace(widget=widget, x_root=win.winfo_x(), y_root=win.winfo_y()))
        self.ov._drag_move(types.SimpleNamespace(x_root=to_x, y_root=to_y))
        self.ov._drag_end(types.SimpleNamespace())

    def _default_pos(self, i: int, count: int = MULL_COUNT) -> list[int]:
        sw = self.ov.root.winfo_screenwidth()
        sh = self.ov.root.winfo_screenheight()
        centers = MULL_CENTER_X.get(count) or MULL_CENTER_X[MULL_COUNT]
        center_x = int(sw * centers[min(i, len(centers) - 1)])
        return [center_x - MULL_BOX_W // 2, int(sh * MULL_CENTER_Y)]


class PaneStructureTest(_Case):
    def test_deck_and_four_mull_panes_exist(self) -> None:
        self.assertEqual(set(self.ov._panes), {"deck"} | _MULL_KEYS)

    def test_mull_title_does_not_collide_with_single_instance_name(self) -> None:
        for key in _MULL_KEYS:
            win = self._pane(key)["win"]
            self.assertIsNot(win, self.ov.root)
            self.assertNotEqual(win.title(), "炉石 AI 助手")
            self.assertEqual(win.title(), "炉石 AI · 留牌建议")

    def test_each_mull_pane_has_its_own_body(self) -> None:
        bodies = [self._pane(key)["body"] for key in sorted(_MULL_KEYS)]
        self.assertEqual(len(set(map(id, bodies))), MULL_COUNT)
        for body in bodies:
            self.assertIsNot(body, self.ov.body)
            self.assertIsNot(body, self._pane("deck")["body"])

    def test_mull_panes_default_to_one_row_under_cards(self) -> None:
        for i, key in enumerate(sorted(_MULL_KEYS)):
            x, y = self._pane(key)["pos"]
            dx, dy = self._default_pos(i)
            self.assertAlmostEqual(x, dx, delta=2)
            self.assertAlmostEqual(y, dy, delta=2)

    def test_mull_panes_spread_wide_enough_to_track_four_cards(self) -> None:
        # 四扇窗要各自对正上面那张牌：第一扇和第四扇的中心至少隔开屏幕 40%，
        # 挤在中间一小条就对不上牌了（真实踩过）。4 张全屏布局跨距约 0.44，
        # 3 张约 0.40，50% 是按旧 1690 窗口化布局（0.66 跨距）写的，不适用全屏。
        sw = self.ov.root.winfo_screenwidth()
        first = self._pane("mull0")["pos"][0]
        last = self._pane("mull3")["pos"][0]
        self.assertGreaterEqual(last - first, int(sw * 0.4))

    def test_dragged_pane_keeps_its_own_place(self) -> None:
        # 手动摆过就不再被自动对齐覆盖；没动过的仍留在自动位置上
        self._drag("mull2", 240, 900)
        moved = list(self._pane("mull2")["pos"])
        self.assertFalse(self.ov._mull_auto[2])
        self.ov._fit_pane("mull2")
        self.assertEqual(list(self._pane("mull2")["pos"]), moved)
        self.assertTrue(self.ov._mull_auto[0])

    def test_mull_geometry_uses_its_own_width(self) -> None:
        self.assertEqual(self.ov.mull_width, MULL_BOX_W)
        self.ov._fit_pane("mull0")
        self.assertEqual(self.ov._last_mull_geoms["mull0"][0], MULL_BOX_W)

    def test_mull_geometry_locks_to_single_line_height(self) -> None:
        # 结论条只一行：锁高后按内容自适应会拉到 50+px 压住卡面文字
        self.ov._fit_pane("mull0")
        self.assertEqual(self.ov._last_mull_geoms["mull0"][1], MULL_BOX_H)

    def test_mull_panes_are_narrower_than_left_window(self) -> None:
        self.assertLess(self.ov.mull_width, self.ov.width)


class DragTest(_Case):
    def test_dragging_one_mull_box_moves_only_it(self) -> None:
        left_before = list(self.ov.pos)
        deck_before = list(self._pane("deck")["pos"])
        others_before = {key: list(self._pane(key)["pos"]) for key in _MULL_KEYS if key != "mull1"}
        self._drag("mull1", 500, 480)
        self.assertNotEqual(list(self._pane("mull1")["pos"]), self._default_pos(1))
        self.assertEqual(list(self.ov.pos), left_before)
        self.assertEqual(list(self._pane("deck")["pos"]), deck_before)
        for key, pos in others_before.items():
            self.assertEqual(list(self._pane(key)["pos"]), pos, "别的留牌窗不该跟着动")


class PersistTest(_Case):
    def test_mull_position_roundtrip(self) -> None:
        self.ov._mull_auto[0] = False
        self.ov._mull_auto[3] = False
        self._pane("mull0")["pos"] = [111, 222]
        self._pane("mull3")["pos"] = [333, 444]
        self.ov._persist()
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(data["mull_layout"], MULL_LAYOUT_VERSION)
        self.assertEqual((data["mull0_x"], data["mull0_y"]), (111, 222))
        self.assertEqual((data["mull3_x"], data["mull3_y"]), (333, 444))
        self.assertNotIn("mull_x", data)
        self.assertNotIn("mid_x", data)

    def test_auto_mull_positions_are_not_persisted(self) -> None:
        # auto 的坐标是算出来的：拖过才写盘，否则下一局换张数也不会重排（真实踩过）
        self.assertTrue(self.ov._mull_auto[0])
        self._pane("mull0")["pos"] = [111, 222]
        self.ov._persist()
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(data["mull0_x"], -1)
        self.assertEqual(data["mull0_y"], -1)
        ov = Overlay(self.db, demo=True)
        try:
            self.assertIs(ov._mull_auto[0], True)
        finally:
            ov.quit()

    def test_old_mull_layout_resets_mull_positions(self) -> None:
        self.state_path.write_text(json.dumps({
            "layout": LAYOUT_VERSION, "mull_layout": MULL_LAYOUT_VERSION - 1,
            "mull0_x": 5, "mull0_y": 6,
        }), encoding="utf-8")
        ov = Overlay(self.db, demo=True)
        try:
            for i, key in enumerate(sorted(_MULL_KEYS)):
                self.assertEqual(list(ov._panes[key]["pos"]), self._default_pos(i))
        finally:
            ov.quit()

    def test_mull_layout_bump_keeps_other_windows_in_place(self) -> None:
        # 只升留牌小窗的版本：手动摆好的牌库窗不能被一起打回默认（真实踩过）
        self.state_path.write_text(json.dumps({
            "layout": LAYOUT_VERSION, "right_x": 1517, "right_y": -3,
            "mull_layout": MULL_LAYOUT_VERSION - 1, "mull0_x": 5, "mull0_y": 6,
        }), encoding="utf-8")
        ov = Overlay(self.db, demo=True)
        try:
            self.assertEqual(list(ov._panes["deck"]["pos"]), [1517, -3])
            self.assertEqual(list(ov._panes["mull0"]["pos"]), self._default_pos(0))
        finally:
            ov.quit()


class RenderTest(_Case):
    def test_each_advice_goes_to_its_own_pane(self) -> None:
        self.ov._render(self._snap(advice=self._advice(3)))
        self.assertIn("留", _texts(self._pane("mull0")["body"]))
        self.assertIn("换", _texts(self._pane("mull1")["body"]))
        # 一扇窗只放一张牌的结论，别把别张的结论塞进来
        self.assertNotIn("换", _texts(self._pane("mull0")["body"]))
        # 结论条没有标题带：牌就在正上方，再压一条「留牌建议」是多余的膏药
        self.assertIsNone(self._pane("mull0")["top"])

    def test_left_window_does_not_show_mulligan_advice(self) -> None:
        self.ov._render(self._snap(advice=self._advice(2)))
        left_texts = _texts(self.ov.body)
        self.assertFalse(any("留牌建议" in t for t in left_texts))
        self.assertFalse(any("寒冰箭" in t for t in left_texts))

    def test_three_card_hand_uses_three_card_centers(self) -> None:
        # 3 张起手卡牌重新居中、间距更大，得换一组中心才对正（用户实测反馈）
        self.ov._render(self._snap(advice=self._advice(3)))
        for i in range(3):
            x, _y = self._pane(f"mull{i}")["pos"]
            dx, _ = self._default_pos(i, 3)
            self.assertAlmostEqual(x, dx, delta=2)
        # 第 4 扇没有对应牌，不该露出来
        self.assertFalse(self._pane("mull3")["win"].winfo_ismapped())

    def test_dragged_pane_not_repositioned_by_count(self) -> None:
        # 手动拖过的窗不参与按张数自动重排
        self._drag("mull1", 240, 900)
        moved = list(self._pane("mull1")["pos"])
        self.ov._render(self._snap(advice=self._advice(3)))
        self.assertEqual(list(self._pane("mull1")["pos"]), moved)

    def test_non_mulligan_phase_hides_panes(self) -> None:
        self.ov._render(self._snap(advice=self._advice(2)))
        self.assertTrue(self.ov._mull_needed)
        self.ov._render(self._snap(phase="playing", advice=[]))
        self.assertFalse(self.ov._mull_needed)
        for key in _MULL_KEYS:
            self.assertFalse(self._pane(key)["win"].winfo_ismapped())

    def test_playing_phase_fallback_advice_still_shows_pane(self) -> None:
        # 有些客户端留牌阶段不给 cardId，等揭示手牌时已进对局，advisor 会补一次
        # 留牌建议（phase=playing 但 mulligan.advice 非空）。没见过留牌阶段的
        # 对局得让它露出来，否则这些客户端根本看不到留牌建议。
        self.ov._render(self._snap(phase="playing", advice=self._advice(1)))
        self.assertTrue(self.ov._mull_needed)
        self.assertIn("留", _texts(self._pane("mull0")["body"]))

    def test_leaving_mulligan_after_seen_closes_panes(self) -> None:
        # 见过留牌阶段就按用户要求：选完立刻收，兜底不再把窗挂在选牌位上。
        self.ov._render(self._snap(advice=self._advice(2)))
        self.assertTrue(self.ov._mull_needed)
        self.ov._render(self._snap(phase="playing", advice=self._advice(2)))
        self.assertFalse(self.ov._mull_needed)
        for key in _MULL_KEYS:
            self.assertFalse(self._pane(key)["win"].winfo_ismapped())

    def test_play_that_does_not_change_advice_keeps_pane_widgets(self) -> None:
        snap = self._snap(advice=self._advice(1))
        self.ov._render(snap)
        before = [list(self._pane(key)["body"].winfo_children()) for key in sorted(_MULL_KEYS)]
        self.assertTrue(before[0])
        snap2 = self._snap(advice=self._advice(1))
        snap2["our"]["mana"] = 10
        self.ov._render(snap2)
        after = [list(self._pane(key)["body"].winfo_children()) for key in sorted(_MULL_KEYS)]
        for b, a in zip(before, after):
            self.assertEqual(len(a), len(b))
            self.assertTrue(all(x is y for x, y in zip(b, a)))


class CardVerdictTest(_Case):
    """每张牌卡正下方只有自己的那一条结论：只有「留/换」一个字。"""

    def test_verdict_only_no_reason_no_name(self) -> None:
        self.ov._render(self._snap(advice=self._advice(2)))
        texts = _texts(self._pane("mull0")["body"]) + _texts(self._pane("mull1")["body"])
        # 用户要求去掉理由：留牌条只剩一个字，理由/牌名/费用都是噪音
        self.assertNotIn("低费法术留着", texts)
        self.assertNotIn("太贵换掉", texts)
        self.assertNotIn("寒冰箭", texts)
        self.assertNotIn("火球术", texts)
        self.assertFalse(any(" · " in t for t in texts))

    def test_keep_card_shows_only_keep(self) -> None:
        self.ov._render(self._snap(advice=[{"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80,
                                          "reason": "低费法术留着"}]))
        texts = _texts(self._pane("mull0")["body"])
        # 每张牌只给一个结论：留的那张不该同时挂着「换」
        self.assertIn("留", texts)
        self.assertNotIn("换", texts)

    def test_swap_card_shows_only_swap(self) -> None:
        self.ov._render(self._snap(advice=[{"action": "swap", "name": "火球术", "cost": 4, "score": 20,
                                           "reason": "太贵换掉"}]))
        texts = _texts(self._pane("mull0")["body"])
        self.assertIn("换", texts)
        self.assertNotIn("留", texts)

    def test_one_verdict_control_per_card(self) -> None:
        self.ov._render(self._snap(advice=self._advice(2)))
        rows = _labelled(self._pane("mull0")["body"]) + _labelled(self._pane("mull1")["body"])
        verdicts = [t for t, _fg in rows if t in ("留", "换")]
        self.assertEqual(verdicts, ["留", "换"], "每张牌各一个结论，别每张都摆两个")

    def test_verdict_carries_colour(self) -> None:
        self.ov._render(self._snap(advice=self._advice(2)))
        rows = dict(_labelled(self._pane("mull0")["body"]))
        rows.update(dict(_labelled(self._pane("mull1")["body"])))
        self.assertNotEqual(rows.get("留"), rows.get("换"), "留和换要用不同颜色")

    def test_unused_panes_stay_empty(self) -> None:
        self.ov._render(self._snap(advice=self._advice(2)))
        for key in ("mull2", "mull3"):
            self.assertEqual(_texts(self._pane(key)["body"]), [])

    def test_collapsed_section_does_not_hide_mulligan_advice(self) -> None:
        # 独立窗的标题已经写着「留牌建议」，里面再套一个可折叠同名区块，
        # 一旦 window.json 里存过折叠状态，结论就全被藏起来（真实踩过）。
        self.ov._collapsed.add("留牌建议")
        self.ov._render(self._snap(advice=self._advice(1)))
        self.assertIn("留", _texts(self._pane("mull0")["body"]))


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
