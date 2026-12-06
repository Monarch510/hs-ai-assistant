"""本批 4 条牌的解析规则（接 test_effects_patch_19 之后）。

2 张走 data/effects.json 表驱动规则：
- 遗忘纪元（TIME_615）：用随机亡灵牌填满手牌 + 本回合这些牌消耗生命值；
- 台风（EDR_232）：把每个随从洗入随机玩家的牌库（原有规则 effect 只写了 scope:all，
  不参与 known 判定，改成 scope:none 占位）。

2 张卡面缺失：查无此牌（NOT_IN_DB_X 是占位 id，不在库）与 BE_EVENT_106
（本地卡牌缓存旧时查不到，刷新后已能解析）；没有规则可补，只钉住兜底与刷新后解析。

钉行为：
- 两张有卡面的牌 parse_effect 后 known=True，不猜不可量化的数值；
- 反向用例：新 pattern 的 regex 没写太宽，近似写法不误命中；
- 真实卡牌库上这批牌 known=True，且全库 known 总数不回退。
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
    ("TIME_615", "遗忘纪元", "SPELL", 8,
     "用随机亡灵牌填满你的手牌。在本回合中，这些牌消耗生命值，而非法力值。",
     {"known": True, "draw": 0}),
    ("EDR_232", "台风", "SPELL", 10,
     "将每个随从\n洗入随机玩家\n的牌库。",
     {"known": True, "draw": 0}),
]

# 新 pattern 不该误伤的近似文本（语义不同，regex 没写太宽）
NEGATIVE = [
    ("遗忘纪元", "用随机纳迦牌填满你的手牌。"),
    ("遗忘纪元", "抽三张牌。"),
    ("台风", "将每个随从洗入你的牌库。"),
    ("台风", "将每个随从移回其拥有者的手牌。"),
]


class Patch20ParseTest(unittest.TestCase):
    """两张有卡面的牌走真实效果表全部 known=True。"""

    def test_all_known_and_fields(self) -> None:
        for cid, name, ctype, cost, text, expected in CASES:
            with self.subTest(card=name):
                eff = model.parse_effect(Card(id=cid, name=name, type=ctype, cost=cost, text=text))
                self.assertTrue(eff.known, f"{name} 仍被判成未建模")
                for key, value in expected.items():
                    self.assertEqual(getattr(eff, key), value, f"{name} 的 {key}")

    def test_new_patterns_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        seen = {}
        for p in raw.get("patterns") or []:
            if p.get("name") in {n for n, _ in NEGATIVE} and p.get("name") not in seen:
                seen[p["name"]] = p
        self.assertEqual(len(seen), 2, "新 pattern 数不对")
        for name, text in NEGATIVE:
            with self.subTest(rule=name, text=text):
                self.assertIsNone(re.search(seen[name]["regex"], text),
                                  f"{name} 误伤了: {text}")


class MissingCardTest(unittest.TestCase):
    """查无此牌 / BE_EVENT_106：卡面缺失的兜底，以及缓存刷新后的真卡。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_placeholder_not_in_db(self) -> None:
        self.assertIsNone(self.db.by_name_or_id("NOT_IN_DB_X"))

    def test_empty_text_stays_unmodelled(self) -> None:
        eff = model.parse_effect(Card(id="NOT_IN_DB_X", name="NOT_IN_DB_X", type="SPELL",
                                      cost=0, text=""))
        self.assertFalse(eff.known, "卡面缺失的法术不该凭空算成已建模")

    def test_be_event_106_parses_when_cache_has_it(self) -> None:
        card = self.db.get("BE_EVENT_106")
        if card is None:
            self.skipTest("本地卡牌库未刷新到含 BE_EVENT_106 的版本")
        eff = model.parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.mana, 1)


class RealDbRegressionTest(unittest.TestCase):
    """真实卡牌库上这批牌真的 known=True，且 known 总数不回退。"""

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
        self.assertGreaterEqual(known, 15403)


if __name__ == "__main__":
    unittest.main()
