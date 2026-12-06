"""本批待补牌：智慧秘典（EX1_180）。

卡面「随机将一张法师法术牌置入你的手牌」是随机生成一张牌进手，不消耗牌库，
引擎无「随机生成」字段，按既有口径以 discover:1 近似手牌+1（与暗影之油同）。
钉住 known=True / discover=1，反向用例挡住「随从牌」「另一职业」「两张」等近似写法。
"""

from __future__ import annotations

import json
import re
import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.paths import EFFECTS_JSON


class WisdomTomeParseTest(unittest.TestCase):
    TEXT = "随机将一张法师法术牌置入你的手牌。"

    def test_real_card_parses(self) -> None:
        db = cards.load()
        card = db.get("EX1_180")
        self.assertIsNotNone(card, "真实卡牌库里应有 EX1_180")
        eff = model.parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.discover, 1)

    def test_synthetic_card_matches_real_card(self) -> None:
        eff = model.parse_effect(Card(
            id="EX1_180", name="智慧秘典", cost=1, type="SPELL",
            card_class="MAGE", text=self.TEXT))
        self.assertTrue(eff.known)
        self.assertEqual(eff.discover, 1)

    def test_rule_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        rules = [p for p in raw["patterns"] if p.get("name") == "智慧秘典"]
        self.assertEqual(len(rules), 1, "智慧秘典规则应恰好一条")
        for text in ("随机将一张法师随从牌置入你的手牌。",
                     "随机将一张另一职业的法术牌置入你的手牌。",
                     "随机将两张法师法术牌置入你的手牌。"):
            with self.subTest(text=text):
                self.assertIsNone(re.search(rules[0]["regex"], text))


if __name__ == "__main__":
    unittest.main()
