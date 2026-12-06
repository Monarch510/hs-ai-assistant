"""本批 4 张牌的解析规则（接 test_effects_patch_17 那批 17 张之后）。

2 张走 data/effects.json 表驱动（石头护手、制造法力饼干），
1 张走 hsai/model_effects.py 内置文本规则（纯净藤蔓），
1 张（法力饼干 YOP_019t）被内置「复原N个法力水晶」规则自然覆盖，只作回归。

钉行为：
- 每张牌 parse_effect 后 known=True，关键字段语义符合预期；
- YOP_019 不被内置「复原」规则误伤成直接返费（它是生成手牌饼干）；
- 反向用例：不该命中的文本匹配不到新 pattern（regex 没写太宽）。
"""

from __future__ import annotations

import json
import re
import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.paths import EFFECTS_JSON

# (id, 名称, 类型, 费用, 卡面文本, 期望字段子集)
CASES = [
    ("BE_558", "石头护手", "WEAPON", 1,
     "在你的英雄攻击后，将你的英雄的5点生命值转化为护甲值。",
     {"armor": 5, "known": True}),
    ("TLC_813", "纯净藤蔓", "SPELL", 1,
     "选择一个随从。如果是友方随从，使其获得+2生命值；如果是敌方随从，使其获得-2生命值。",
     {"buff_hp": 2, "known": True}),
    ("YOP_019", "制造法力饼干", "SPELL", 2,
     "将一张可以复原两个法力水晶的饼干置入你的手牌。",
     {"draw": 1, "mana": 0, "known": True}),
    ("YOP_019t", "法力饼干", "SPELL", 0,
     "复原两个法力水晶。",
     {"mana": 2, "known": True}),
]

# 新 pattern 不该误伤的文本（近似写法，但语义不同）
NEGATIVE = [
    # 直接复原水晶（滋养一族）：不该被「制造法力饼干」命中（没有「饼干置入手牌」）
    ("YOP_019t", "复原两个法力水晶。"),
    # 普通护甲收益：不该被「石头护手」命中（没有生命值转换代价）
    ("ARMOR_UP", "获得5点护甲值。"),
]


class Patch18ParseTest(unittest.TestCase):
    """4 张牌在真实效果表 + 真实内置规则下全部 known=True。"""

    def test_all_known_and_fields(self) -> None:
        for cid, name, ctype, cost, text, expected in CASES:
            with self.subTest(card=name):
                eff = model.parse_effect(Card(id=cid, name=name, type=ctype, cost=cost, text=text))
                self.assertTrue(eff.known, f"{name} 仍被判成未建模")
                for key, value in expected.items():
                    self.assertEqual(getattr(eff, key), value, f"{name} 的 {key}")

    def test_cookie_spell_not_counted_as_direct_mana(self) -> None:
        # 制造法力饼干是「生成手牌」不是「直接返费」：内置复原规则必须让位
        eff = model.parse_effect(Card(id="YOP_019", name="制造法力饼干", type="SPELL",
                                      cost=2, text="将一张可以复原两个法力水晶的饼干置入你的手牌。"))
        self.assertEqual(eff.mana, 0)
        self.assertEqual(eff.draw, 1)

    def test_new_patterns_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        wanted = ("石头护手", "制造法力饼干")
        seen = {}
        for p in raw.get("patterns") or []:
            if p.get("name") in wanted and p.get("name") not in seen:
                seen[p["name"]] = p
        self.assertEqual(len(seen), 2, "新 pattern 数不对")
        for _, text in NEGATIVE:
            for pat in seen.values():
                with self.subTest(rule=pat["name"], text=text):
                    self.assertIsNone(re.search(pat["regex"], text),
                                      f"{pat['name']} 误伤了: {text}")


class RealDbRegressionTest(unittest.TestCase):
    """真实卡牌库上，这批牌真的 known=True，且 known 总数不回退。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_batch_cards_known(self) -> None:
        for cid, name, *_ in CASES:
            card = self.db.by_id.get(cid)
            if card is None:
                continue
            with self.subTest(card=name):
                self.assertTrue(model.parse_effect(card).known, f"{name}({cid}) 在真实库里仍未建模")

    def test_known_count_never_goes_back(self) -> None:
        known = sum(1 for c in self.db.by_id.values() if model.parse_effect(c).known)
        self.assertGreaterEqual(known, 14981)


if __name__ == "__main__":
    unittest.main()
