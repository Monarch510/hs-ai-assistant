"""本轮待补清单的 4 张牌：魔网枢纽 / 变形术：野猪 / 鹰身人之爪 / 辛艾萨莉。

规则本体在 data/effects.json（前 3 张）与 hsai/model_effects.py（辛艾萨莉的
「召唤一个友方随从的复制」文本规则 + LOCATION 类型兜底），这里只钉行为：
- 4 张牌 parse_effect 后 known=True 且关键字段语义正确；
- 反向用例：不该命中的文本匹配不到新规则（regex 没写太宽）；
- 占位守卫：魔网枢纽的 {0} 减费按表给 -2 近似，不吃默认替换值。

「查无此牌」是卡牌库覆盖缺口（NOT_IN_DB_X 不在库里），不是解析规则缺口，
本补丁不涉及。

主用例的效果表换成只含这 3 条新规则的最小表（按 name 从真实文件提取），
避免其它规则互相影响；辛艾萨莉走内置规则，不受表影响。
"""

from __future__ import annotations

import json
import re
import unittest
from unittest import mock

from hsai.cards import Card
from hsai import model
from hsai.paths import EFFECTS_JSON

NEW_RULE_NAMES = ("魔网枢纽", "变形术：野猪", "鹰身人之爪")

# 卡面文本与真实卡牌库一致（含 {0} 占位符与富文本标记）
CASES = [
    ("魔网枢纽", "SPELL", "抽一张牌，其法力值消耗减少（{0}）点。1抽{1}张牌，其法力值消耗减少（{0}）点。",
     {"draw": 1, "cost_delta_self": -2}),
    ("变形术：野猪", "SPELL", "使一个随从变形成为一个4/2并具有<b>冲锋</b>的野猪。",
     {"destroy": True, "scope": "target"}),
    # 纯关键词占位：scope:none 只表示「没动作」，parse_effect 内部仍落成 target
    ("鹰身人之爪", "SPELL", "<b>圣盾</b>，<b>风怒</b>",
     {}),
]

# 不该被新规则命中的文本
NEGATIVE_TEXTS = [
    "造成3点伤害",
    "消灭一个随从",
    "抽两张牌",
    "使一个随从变形成为一只0/1并具有嘲讽的青蛙。",
    "召唤一个友方随从的复制。",
]


def _card(text: str, name: str = "测试牌", ctype: str = "SPELL", cost: int = 0) -> Card:
    return Card(id="T_RULE_2026_12", name=name, type=ctype, cost=cost, text=text)


class NewRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        by_name = {p.get("name"): p for p in raw.get("patterns") or []}
        missing = [n for n in NEW_RULE_NAMES if n not in by_name]
        assert not missing, f"data/effects.json 缺少规则: {missing}"
        cls.patterns = [by_name[n] for n in NEW_RULE_NAMES]

    def setUp(self) -> None:
        # 效果表只含这 3 条，别人的规则不参与
        table = {"keywords": {}, "patterns": self.patterns}
        patcher = mock.patch.object(model, "_EFFECT_TABLE", table)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_new_rules_parse(self) -> None:
        """3 条表规则各自 known=True 且关键字段正确。"""
        for name, ctype, text, expected in CASES:
            with self.subTest(name=name):
                eff = model.parse_effect(_card(text, name, ctype))
                self.assertTrue(eff.known, f"{name} 不该被判成未建模")
                for key, value in expected.items():
                    self.assertEqual(getattr(eff, key), value, f"{name} 的 {key}")

    def test_xinzalis_copy_summon(self) -> None:
        """辛艾萨莉（TIME_211t2，地标）：「召唤一个友方随从的一个复制」按召唤近似。"""
        eff = model.parse_effect(_card("召唤一个友方随从的一个复制。",
                                       "辛艾萨莉", "LOCATION", 4))
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 1)
        self.assertEqual(eff.scope, "friendly")

    def test_location_type_fallback(self) -> None:
        """地标即使效果没命中任何规则，也不再被判成未建模（已知类型兜底）。"""
        eff = model.parse_effect(_card("某种还没建模的地标效果。", "测试地标", "LOCATION", 2))
        self.assertTrue(eff.known)

    def test_regex_not_too_wide(self) -> None:
        """不该命中的文本匹配不到任何一条新规则。"""
        for text in NEGATIVE_TEXTS:
            for pat in self.patterns:
                with self.subTest(text=text, rule=pat["name"]):
                    self.assertIsNone(re.search(pat["regex"], text))

    def test_unrelated_spell_stays_unknown(self) -> None:
        """最小表下，未命中新规则的法术仍然 known=False。"""
        eff = model.parse_effect(_card("随机将一张随从牌置入你的手牌。"))
        self.assertFalse(eff.known)


class EffectsJsonFormatTest(unittest.TestCase):
    def test_real_file_loads_and_contains_new_rules(self) -> None:
        """真实 data/effects.json 格式合法，3 条新规则都在且字段齐全。"""
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        patterns = raw.get("patterns") or []
        by_name = {p.get("name"): p for p in patterns}
        for name in NEW_RULE_NAMES:
            self.assertIn(name, by_name, f"缺少规则 {name}")
            pat = by_name[name]
            self.assertTrue(pat.get("regex"), f"{name} 的 regex 为空")
            self.assertIsInstance(pat.get("effect"), dict, f"{name} 的 effect 不是对象")
            re.compile(pat["regex"])  # 能编译


if __name__ == "__main__":
    unittest.main()
