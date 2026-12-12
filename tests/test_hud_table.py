"""对战信息竖列表：五行取值 + 附加行。读不到显示「未知」，与 hud_row 同口径。"""

from __future__ import annotations

import unittest

from hsai.ui_text import HUD_ROWS, hud_extra, hud_row, hud_table


class HudTableTest(unittest.TestCase):
    def setUp(self):
        self.side = {
            "health": 24, "armor": 5, "hand_count": 4, "deck_count": 17,
            "board": [{"atk": 2}, {"atk": 3}], "weapon": {"atk": 2, "durability": 3},
        }

    def test_rows_are_fixed_five_and_in_order(self):
        self.assertEqual(HUD_ROWS, ("血量", "护甲", "法力", "手牌数", "牌库数", "场攻"))
        vals = hud_table(self.side)
        self.assertEqual(tuple(vals), HUD_ROWS)
        self.assertEqual(vals["血量"], "24")
        self.assertEqual(vals["护甲"], "5")
        self.assertEqual(vals["法力"], "未知")  # 没给上限，别猜 0
        self.assertEqual(vals["手牌数"], "4")
        self.assertEqual(vals["牌库数"], "17")
        self.assertEqual(vals["场攻"], "7")     # 场面 2+3 + 武器 2

    def test_mana_current_over_max(self):
        vals = hud_table({**self.side, "mana": 3, "max_mana": 5})
        self.assertEqual(vals["法力"], "3/5")
        vals = hud_table({**self.side, "mana": 0, "max_mana": 5})
        self.assertEqual(vals["法力"], "0/5")   # 真 0 照写，别当成读不到

    def test_unknown_values(self):
        vals = hud_table({"health": 30, "armor": 0, "hand_count": None,
                          "deck_count": None, "board": []})
        self.assertEqual(vals["护甲"], "0")     # 真 0 也要写出来，不能留空
        self.assertEqual(vals["法力"], "未知")  # 缺字段不猜 0
        self.assertEqual(vals["手牌数"], "未知")
        self.assertEqual(vals["牌库数"], "未知")
        self.assertEqual(vals["场攻"], "0")
        vals = hud_table({**self.side, "mana": 3, "max_mana": 0})
        self.assertEqual(vals["法力"], "未知")  # 上限 0 也是读不到

    def test_estimated_deck_marked(self):
        vals = hud_table({**self.side, "deck_count": 12, "deck_estimated": True})
        self.assertEqual(vals["牌库数"], "约12")

    def test_extra_rows_keep_secrets_weapon_quests(self):
        side = {**self.side,
                "secrets": [{"name": "爆炸陷阱"}, None],
                "quests": [{"name": "任务", "progress": 2, "total": 5}],
                "ongoing": [{"name": "持续法术"}]}
        text = hud_extra(side, "对方")
        self.assertIn("对方", text)
        self.assertIn("奥秘 2（未知 1）", text)
        self.assertIn("武器 2/3", text)
        self.assertIn("任务", text)
        self.assertIn("持续法术", text)

    def test_extra_empty_side(self):
        self.assertEqual(hud_extra({}, "我方"), "")

    def test_hud_row_unchanged(self):
        """新增表格函数不影响旧的一行式输出（多个测试钉死它）。"""
        row = hud_row(self.side, "对手")
        self.assertIn("对手 24 血", row)
        self.assertIn("5 甲", row)
        self.assertIn("法力 未知", row)
        self.assertIn("手牌 4", row)
        self.assertIn("牌库 17", row)
        self.assertIn("场攻 7", row)
        row = hud_row({**self.side, "mana": 3, "max_mana": 5}, "对手")
        self.assertIn("法力 3/5", row)


if __name__ == "__main__":
    unittest.main()
