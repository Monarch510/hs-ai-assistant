"""牌库剩余行：行内只留费用/按类型着色的名称，抽取率与卡面详情靠悬停 tooltip。"""
from __future__ import annotations

import copy
import unittest

from hsai.cards import Card
from hsai.ui_theme import TYPE_COLOR
from hsai.ui_render import _TIP_HEIGHT, _TIP_WIDTH, _deck_tip_lines

from tests.test_overlay_revamp import (
    _Case, _bound, _label_text, _pack_side, _walk,
)


def _fg(widget) -> str:
    try:
        return str(widget.cget("fg"))
    except Exception:
        return ""


class DeckRowLayoutTest(_Case):
    def test_row_shows_cost_and_name_only(self) -> None:
        snap = self._deck_snap(12)
        snap["deck"]["cards"][0].update({"type_cn": "随从", "func_tags": ["治疗"]})
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render(snap)
        labels = [w for w in _walk(self.ov._deck_list) if isinstance(_label_text(w), str)]
        texts = [_label_text(w) for w in labels]
        name = next(t for t in texts if "第1张牌" in t)
        # 名称 Label 只剩名字和剩余张数，类型/功能标签/费用/百分比都不在里面
        self.assertEqual(name.strip(), "第1张牌 ×1")
        self.assertNotIn("[", name)
        self.assertNotIn("%", name)
        # 费用是单独一个 Label，贴在行首（left）
        cost = next(w for w in labels if _label_text(w).strip() == "1")
        self.assertEqual(_pack_side(cost), "left")
        # 抽取率不再占列表：整行都不该出现百分比
        self.assertFalse(any("%" in t for t in texts), "抽取率只放详情，不进列表")

    def test_row_name_colored_by_card_type(self) -> None:
        types = ["随从", "法术", "武器", "地标"]
        snap = self._deck_snap(4)
        for c, t in zip(snap["deck"]["cards"], types):
            c["type_cn"] = t
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render(snap)
        labels = [w for w in _walk(self.ov._deck_list) if isinstance(_label_text(w), str)]
        for t in types:
            name = next(w for w in labels if f"第{types.index(t) + 1}张牌" in _label_text(w))
            self.assertEqual(_fg(name), TYPE_COLOR[t], f"{t} 应该用专属颜色")

    def test_row_widgets_bind_enter_and_leave(self) -> None:
        snap = self._deck_snap(6)
        self.ov._collapsed.discard("牌库剩余")
        self.ov._render(snap)
        rows = [w for w in self.ov._deck_list.winfo_children()]
        self.assertTrue(rows)
        for row in rows:
            # 真 tkinter 的 bind() 不带 seq 时返回当前回调，可用来判定是否已绑
            for w in [row, *list(_walk(row))]:
                self.assertTrue(_bound(w, "<Enter>"), "每行要绑 Enter 才能弹 tooltip")
                self.assertTrue(_bound(w, "<Leave>"), "每行要绑 Leave 才能收 tooltip")


class DeckTipLinesTest(unittest.TestCase):
    def test_tip_has_full_card_text_and_attrs(self) -> None:
        card = Card(id="CS2_029", name="火球术", cost=4, card_class="MAGE",
                    type="SPELL", rarity="FREE", text="<b>造成 $6 点伤害</b>")
        lines = _deck_tip_lines(card, 2, "12%", func_tags=["斩杀", "单解"])
        joined = "\n".join(lines)
        self.assertIn("火球术", joined)
        self.assertIn("4 费", joined)
        self.assertIn("法术", joined)
        self.assertIn("基本", joined)              # 稀有度中文名
        self.assertIn("造成 6 点伤害", joined)     # 卡面文字去掉富文本标记
        self.assertIn("斩杀·单解", joined)
        self.assertIn("剩余 ×2", joined)
        self.assertIn("12%", joined)

    def test_tip_minion_shows_attack_health(self) -> None:
        card = Card(id="X", name="测试随从", cost=3, type="MINION",
                    atk=3, health=2, rarity="RARE")
        joined = "\n".join(_deck_tip_lines(card, 1, "5%"))
        self.assertIn("3/2", joined)
        self.assertIn("稀有", joined)

    def test_tip_weapon_shows_durability(self) -> None:
        card = Card(id="W", name="测试武器", cost=2, type="WEAPON",
                    atk=3, durability=2, rarity="EPIC")
        joined = "\n".join(_deck_tip_lines(card, 1, "5%"))
        self.assertIn("耐久 2", joined)
        self.assertIn("史诗", joined)

    def test_tip_minion_shows_race(self) -> None:
        card = Card(id="B", name="测试野兽", cost=2, type="MINION",
                    atk=2, health=3, races=("BEAST",))
        joined = "\n".join(_deck_tip_lines(card, 1, "5%"))
        self.assertIn("野兽", joined)

    def test_tip_spell_shows_school(self) -> None:
        card = Card(id="S", name="测试法术", cost=2, type="SPELL",
                    spell_school="FIRE")
        joined = "\n".join(_deck_tip_lines(card, 1, "5%"))
        self.assertIn("火焰", joined)

    def test_tip_shows_four_axis_scores(self) -> None:
        card = Card(id="CS2_029", name="火球术", cost=4, type="SPELL",
                    text="造成6点伤害")
        joined = "\n".join(_deck_tip_lines(card, 1, "5%"))
        self.assertIn("维度：", joined)
        for axis in ("场面", "资源", "伤害", "治疗"):
            self.assertIn(axis, joined)
        self.assertIn("伤害 6", joined)

    def test_tip_minion_axis_includes_stats(self) -> None:
        card = Card(id="X", name="测试随从", cost=3, type="MINION",
                    atk=3, health=2)
        joined = "\n".join(_deck_tip_lines(card, 1, "5%"))
        self.assertIn("场面 5", joined)


class DeckTipWindowTest(_Case):
    def _tip(self, payload=None):
        self.ov._hide_deck_tip()
        self.ov._show_deck_tip(payload or {"id": "CS2_029", "name": "火球术",
                                           "cost": 4, "count": 2, "rate": "12%"},
                               1500, 900)
        return self.ov._deck_tip_win

    def test_tip_is_horizontally_centered(self) -> None:
        self._tip()
        # 用渲染时记下的几何断言：真 Tk 未映射窗 winfo_width 读到固定值，
        # 但布局算出来的 (w, x) 是准的
        w, h, x, y = self.ov._deck_tip_geom
        sw = self.ov.root.winfo_screenwidth()
        self.assertLess(abs((x + w / 2) - sw / 2), 2, "弹窗要水平居中")

    def test_tip_has_fixed_large_size(self) -> None:
        self._tip()
        w, h, x, y = self.ov._deck_tip_geom
        self.assertEqual(w, _TIP_WIDTH, "详情窗宽度固定")
        self.assertEqual(h, _TIP_HEIGHT, "详情窗高度固定")
        self.assertGreaterEqual(w, 400, "先尽量做大一点")

    def test_tip_uses_larger_font(self) -> None:
        tip = self._tip()
        # 只取有文字的 Label：标题带/金线是 Frame，没有 font 可读
        labels = [w for w in _walk(tip) if _label_text(w)]
        fonts = [str(w.cget("font")) for w in labels]
        # 详情字号 = 玩家字号 + 1，比旧的 font_size-1 大
        want = str(self.ov.font_size + 1)
        self.assertTrue(all(want in f for f in fonts), fonts)
        self.assertTrue(any("bold" in f for f in fonts), "标题要加粗")


if __name__ == "__main__":
    unittest.main()
