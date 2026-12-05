"""留牌建议按起手牌的位置横排：一列对一张牌，结论落在那张牌正下方。

起手就是并排的 3 张（后手 4 张），竖着列一长条时眼睛得来回数行；
按列横排以后，左中右就是游戏里那几张牌的顺序，留/换直接读该列。
"""

from __future__ import annotations

import unittest

from tests.test_mulligan_pane import _Case, _texts


class RowLayoutTest(_Case):
    def _three(self) -> list[dict]:
        return [
            {"action": "keep", "name": "寒冰箭", "cost": 1, "score": 80, "reason": "低费法术留着"},
            {"action": "swap", "name": "火球术", "cost": 4, "score": 20, "reason": "太贵换掉"},
            {"action": "keep", "name": "森金持盾卫士", "cost": 4, "score": 62, "reason": "嘲讽能挡住打脸"},
        ]

    def _row(self) -> list:
        body = self.ov._panes["mull"]["body"]
        rows = [c for c in body.winfo_children() if c.winfo_children()]
        self.assertTrue(rows, "留牌窗里应该有内容")
        return rows[0].winfo_children()

    @staticmethod
    def _side(widget) -> str:
        """真 tkinter 用 pack_info，替身用记下的 _layout。"""
        try:
            return str(widget.pack_info().get("side", ""))
        except Exception:
            return str(getattr(widget, "_layout", {}).get("side", ""))

    def test_cards_are_siblings_in_one_row(self) -> None:
        self.ov._render(self._snap(advice=self._three()))
        cols = self._row()
        self.assertEqual(len(cols), 3, "三张起手牌要并排成三列，而不是竖着叠三行")
        for col in cols:
            self.assertEqual(self._side(col), "left", "每列都要横着排")

    def test_each_column_has_its_own_verdict(self) -> None:
        self.ov._render(self._snap(advice=self._three()))
        verdicts = []
        for col in self._row():
            texts = _texts(col)
            got = [t for t in texts if t in ("留", "换")]
            self.assertEqual(len(got), 1, f"一列只能有一个结论：{texts}")
            verdicts.append(got[0])
        self.assertEqual(verdicts, ["留", "换", "留"], "结论顺序要和起手牌顺序一致")

    def test_verdict_belongs_to_its_own_card(self) -> None:
        self.ov._render(self._snap(advice=self._three()))
        pairs = []
        for col in self._row():
            texts = _texts(col)
            name = next((t for t in texts if t in ("寒冰箭", "火球术", "森金持盾卫士")), "")
            verdict = next((t for t in texts if t in ("留", "换")), "")
            pairs.append((name, verdict))
        self.assertEqual(pairs, [("寒冰箭", "留"), ("火球术", "换"), ("森金持盾卫士", "留")])

    def test_four_cards_still_fit_one_row(self) -> None:
        advice = self._three() + [
            {"action": "swap", "name": "暴风雪", "cost": 6, "score": 18, "reason": "太高费"},
        ]
        self.ov._render(self._snap(advice=advice))
        cols = self._row()
        self.assertEqual(len(cols), 4, "后手四张也要横着排成四列")
        self.assertTrue(all(self._side(c) == "left" for c in cols))

    def test_pane_is_wide_enough_for_four_cards(self) -> None:
        # _render_mulligan 里每列最少 64 宽，四列加边距就是窗宽下限
        self.assertGreaterEqual(self.ov.mull_width, 4 * 64 + 12,
                                "四列并排要有地方放，窗宽得跟着横排走")
