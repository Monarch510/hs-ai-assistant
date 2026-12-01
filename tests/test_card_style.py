"""卡牌库风格：稀有度宝石色竖条、标题金线、居中详情窗的稀有度描边。

配色是照炉石卡牌库来的：普通白/稀有蓝/史诗紫/传说橙。牌库行左侧一条
3px 竖条就够认出稀有度，标题带比卡片底亮一档 + 一条金线做出分层。
"""

from __future__ import annotations

import unittest

from hsai.ui_theme import GOLD, PANEL_HI, RARITY_COLOR, RARITY_EDGE
from hsai.ui_render import _TIP_HEIGHT, _TIP_WIDTH

from tests.test_overlay_revamp import _Case, _label_text, _walk


def _bg(widget) -> str:
    try:
        return str(widget.cget("bg"))
    except Exception:
        return ""


def _bg_list(widget) -> list[str]:
    return [_bg(w) for w in [widget, *_walk(widget)]]


class DeckRowRarityTest(_Case):
    def test_row_stripe_matches_rarity(self) -> None:
        rarities = ["传说", "史诗", "稀有", "普通"]
        snap = self._deck_snap(4)
        for c, r in zip(snap["deck"]["cards"], rarities):
            c["rarity"] = r
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render(snap)
        rows = list(self.ov._deck_list.winfo_children())
        self.assertEqual(len(rows), 4)
        for row, r in zip(rows, rarities):
            self.assertIn(RARITY_COLOR[r], _bg_list(row), f"{r} 要有稀有度竖条")

    def test_missing_rarity_falls_back_to_common(self) -> None:
        snap = self._deck_snap(2)
        for c in snap["deck"]["cards"]:
            c.pop("rarity", None)
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render(snap)
        row = list(self.ov._deck_list.winfo_children())[0]
        # 老快照没有 rarity：退回普通色，不留空洞，也不编一个稀有度
        self.assertIn(RARITY_EDGE, _bg_list(row))


class SectionHeaderStyleTest(_Case):
    def test_section_header_band_and_gold_rule(self) -> None:
        self.ov._render(self._deck_snap(4))
        bands = _bg_list(self.ov.body)
        self.assertIn(PANEL_HI, bands, "标题带要比卡片底亮一档")
        # 金线是 height=1 的细 Frame：只看底色会撞上金色文字，所以按控件类型找
        rules = [w for w in _walk(self.ov.body) if _bg(w) == GOLD]
        self.assertTrue(rules, "标题带下面要压一条金线")


class TipRarityEdgeTest(_Case):
    def _tip(self, rarity: str, cid: str = "ZZZ_NOT_IN_DB"):
        self.ov._hide_deck_tip()
        self.ov._show_deck_tip({"id": cid, "name": "测试牌", "cost": 4,
                                "count": 2, "rate": "12%", "rarity": rarity},
                               1500, 900)
        return self.ov._deck_tip_win

    def test_tip_border_matches_rarity(self) -> None:
        for r in ("传说", "史诗", "稀有"):
            tip = self._tip(r)
            self.assertEqual(str(tip.cget("highlightbackground")), RARITY_COLOR[r],
                             f"{r} 详情窗描边要用宝石色")

    def test_tip_keeps_fixed_size_and_big_font(self) -> None:
        tip = self._tip("传说")
        w, h, _x, _y = self.ov._deck_tip_geom
        self.assertEqual((w, h), (_TIP_WIDTH, _TIP_HEIGHT))
        size = str(self.ov.font_size + 1)
        fonts = [str(w.cget("font")) for w in _walk(tip) if _label_text(w)]
        self.assertTrue(fonts)
        self.assertTrue(all(size in f for f in fonts), fonts)
        self.assertTrue(any("bold" in f for f in fonts), "标题要加粗")


if __name__ == "__main__":
    unittest.main()
