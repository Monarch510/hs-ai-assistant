"""两扇窗样式统一：左窗跟右窗（牌库剩余）用同一套标题带、内边距、徽章配色。

为什么值得钉住：两条窗口的样式各写各的，改一处另一处不动，看着就是两个
程序拼在一起。基准是右窗：PANEL_HI 标题带 + 金色标题 + 一条金线 + body 内
边距 6；行首的数字徽章也是 PANEL_HI 底 + 金色字。左窗必须跟住这四条。
"""

from __future__ import annotations

import copy
import unittest

from hsai.ui_theme import GOLD, GREEN, PANEL_HI, RED

from tests.test_overlay_revamp import _Case, _label_text, _walk


def _opt(widget, key: str):
    """读控件选项：替身记在 _opts 里，真 tkinter 走 cget。"""
    opts = getattr(widget, "_opts", None)
    if isinstance(opts, dict) and key in opts:
        return opts[key]
    try:
        return widget.cget(key)
    except Exception:
        return None


def _pad(widget) -> tuple[str, str]:
    """读 Frame 的内部边距。

    padx/pady 是 Frame 自己的选项（控件内缩），不是 pack 参数 —— 一开始按
    pack_info 读，两扇窗都读成 0，测了个寂寞。
    """
    return (str(_opt(widget, "padx")), str(_opt(widget, "pady")))


class ShellMatchesPaneTest(_Case):
    """左窗的外壳要和卫星窗长得一样。"""

    def test_header_title_is_gold_like_pane_title(self) -> None:
        pane_label = self.ov._panes["deck"]["label"]
        # 牌库窗标题带是 PANEL_HI + GOLD：左窗标题必须同色，否则像两套皮肤
        self.assertEqual(str(_opt(pane_label, "fg")).lower(), GOLD)
        self.assertEqual(str(_opt(self.ov.header_label, "fg")).lower(), GOLD)
        self.assertEqual(str(_opt(self.ov.header_label, "bg")).lower(), PANEL_HI)
        self.assertEqual(str(_opt(pane_label, "bg")).lower(), PANEL_HI)

    def test_header_title_font_matches_pane_title(self) -> None:
        pane_font = _opt(self.ov._panes["deck"]["label"], "font")
        self.assertEqual(str(_opt(self.ov.header_label, "font")), str(pane_font))

    def test_body_padding_matches_pane_body(self) -> None:
        pane_body = self.ov._panes["deck"]["body"]
        self.assertEqual(_pad(self.ov.body), _pad(pane_body))
        self.assertEqual(_pad(pane_body), ("6", "6"))

    def test_collapsed_bar_matches_header(self) -> None:
        """收起后的细条是「缩起来的标题栏」，两处必须同一套配色。"""
        self.assertEqual(str(_opt(self.ov.bar, "bg")).lower(), PANEL_HI)
        self.assertEqual(str(_opt(self.ov.bar_label, "fg")).lower(), GOLD)
        self.assertEqual(str(_opt(self.ov.bar_label, "bg")).lower(), PANEL_HI)
        self.assertEqual(str(_opt(self.ov.bar_label, "font")),
                         str(_opt(self.ov.header_label, "font")))


class BadgeMatchesDeckTest(_Case):
    """行首数字徽章统一成牌库行那种「宝石托」：PANEL_HI 底 + 金色字。"""

    def _deck_badge_look(self) -> tuple[str, str]:
        """渲染一次牌库并把费用徽章的 (底色, 字色) 抄下来。

        不能留控件本身：下一帧换副牌时牌库窗会重建，老的控件已经被 destroy，
        再去 cget 只能读到空值。
        """
        snap = self._deck_snap(2)
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render(snap)
        row = list(self.ov._deck_list.winfo_children())[0]
        cost = str(snap["deck"]["cards"][0].get("cost"))
        for w in [row, *_walk(row)]:
            if _label_text(w) == cost:
                return (str(_opt(w, "bg")).lower(), str(_opt(w, "fg")).lower())
        self.fail("牌库行里找不到费用徽章")

    def _assert_same_look(self, badge, look: tuple[str, str]) -> None:
        self.assertEqual((str(_opt(badge, "bg")).lower(),
                          str(_opt(badge, "fg")).lower()), look)

    def test_advice_rank_badge_matches_deck_cost_badge(self) -> None:
        look = self._deck_badge_look()
        self.assertEqual(look, (PANEL_HI.lower(), GOLD.lower()))
        snap = self._deck_snap(2)
        snap["advice"] = {"lines": [{"rank": 1, "title": "打脸", "score": 9}],
                          "lethal": False, "defense": []}
        self.ov._render(snap)
        badges = [w for w in _walk(self.ov._advice_list) if _label_text(w) == "1"]
        self.assertTrue(badges, "建议行要有序号徽章")
        for badge in badges:
            self._assert_same_look(badge, look)

    def test_mulligan_pane_keeps_verdict_colours(self) -> None:
        # 留牌结论条只剩「留/换 + 理由」一行，不再抄牌名与费用；
        # 但留/换的绿红色必须还是主窗那套，别自己另配一份。
        snap = copy.deepcopy(self.snap)
        snap["phase"] = "mulligan"
        snap["mulligan"] = {"advice": [{"action": "keep", "name": "寒冰箭",
                                        "cost": 1, "score": 80, "reason": "低费"},
                                       {"action": "swap", "name": "火球术",
                                        "cost": 4, "score": 20, "reason": "太贵"}]}
        self.ov._render(snap)
        seen = {t: str(_opt(w, "fg")).lower()
                for w in _walk(self.ov._panes["mull0"]["body"])
                for t in (_label_text(w),) if t in ("留", "换")}
        self.assertEqual(seen.get("留"), GREEN.lower())
        seen2 = {t: str(_opt(w, "fg")).lower()
                 for w in _walk(self.ov._panes["mull1"]["body"])
                 for t in (_label_text(w),) if t in ("留", "换")}
        self.assertEqual(seen2.get("换"), RED.lower())


if __name__ == "__main__":
    unittest.main()
