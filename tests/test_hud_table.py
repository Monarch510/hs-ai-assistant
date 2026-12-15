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

    def test_missing_health_and_armor_show_unknown(self):
        """缺字段 ≠ 0：读不到要显「未知」，猜个 0 会让人误判斩杀线。"""
        vals = hud_table({"hand_count": 3, "deck_count": 5, "board": []})
        self.assertEqual(vals["血量"], "未知")
        self.assertEqual(vals["护甲"], "未知")

    def test_real_zero_health_and_armor_still_show_zero(self):
        """真 0 照写 0：与「未知」必须能分开看。"""
        vals = hud_table({"health": 0, "armor": 0, "hand_count": 3,
                          "deck_count": 5, "board": []})
        self.assertEqual(vals["血量"], "0")
        self.assertEqual(vals["护甲"], "0")

    def test_missing_weapon_atk_keeps_attack_sum_a_number(self):
        # 场攻是加出来的：武器读不到只能当 0 加，不能把整项变成 None/「未知」
        self.assertEqual(hud_table({**self.side, "weapon": {}})["场攻"], "5")
        self.assertEqual(hud_table({**self.side, "weapon": None})["场攻"], "5")
        self.assertNotIn("武器", hud_extra({**self.side, "weapon": {"atk": None}}, "我方"))

    def test_hud_row_missing_health_shows_unknown(self):
        row = hud_row({"hand_count": 1, "deck_count": 5, "board": []}, "我方")
        self.assertIn("我方 未知 血", row)
        self.assertIn("场攻 0", row)


if __name__ == "__main__":
    unittest.main()
