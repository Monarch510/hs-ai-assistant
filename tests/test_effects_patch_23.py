"""本批待补牌：窃贼工具（JAIL_706）、直面托维尔（CATA_560）。

窃贼工具「随机获取两张…法术牌」是随机生成两张牌进手，引擎无「随机生成」
字段，按既有口径以 discover:2 近似手牌+2（与暗影之油/小偷小摸同）；减费不建模。

直面托维尔「召唤本局使用过的每个 1 费随从」数量随对局浮动、身材由具体随从
决定，引擎无法预知，按亡灵腐液口径以 scope:none 占位（已知但不可量化），
不猜数量/身材。用例钉住 known=True，反向用例挡住别的召唤/消灭写法。
"""

from __future__ import annotations

import json
import re
import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.paths import EFFECTS_JSON


class BurglarToolsParseTest(unittest.TestCase):
    TEXT = "随机获取两张法力值消耗为（4）的法术牌，其法力值消耗减少（2）点。"

    def test_real_card_parses(self) -> None:
        db = cards.load()
        card = db.get("JAIL_706")
        self.assertIsNotNone(card, "真实卡牌库里应有 JAIL_706")
        eff = model.parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.discover, 2)

    def test_synthetic_card_matches_real_card(self) -> None:
        eff = model.parse_effect(Card(
            id="JAIL_706", name="窃贼工具", cost=3, type="SPELL",
            card_class="ROGUE", text=self.TEXT))
        self.assertTrue(eff.known)
        self.assertEqual(eff.discover, 2)

    def test_rule_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        rules = [p for p in raw["patterns"] if p.get("name") == "窃贼工具"]
        self.assertEqual(len(rules), 1, "窃贼工具规则应恰好一条")
        for text in ("随机获取三张法力值消耗为（4）的法术牌。",
                     "随机获取两张法力值消耗为（4）的随从牌。",
                     "随机获取两张其他职业的法力值消耗为（1）的法术牌。"):
            with self.subTest(text=text):
                self.assertIsNone(re.search(rules[0]["regex"], text))


class FaceTolvirParseTest(unittest.TestCase):
    TEXT = "召唤你在本局对战中使用过的每个法力值消耗为（1）的\n随从。"

    def test_real_card_parses(self) -> None:
        db = cards.load()
        card = db.get("CATA_560")
        self.assertIsNotNone(card, "真实卡牌库里应有 CATA_560")
        eff = model.parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_count, eff.summon_atk, eff.summon_hp), (1, 0, 0))

    def test_synthetic_card_matches_real_card(self) -> None:
        eff = model.parse_effect(Card(
            id="CATA_560", name="直面托维尔", cost=4, type="SPELL",
            card_class="HUNTER", text=self.TEXT))
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_count, eff.summon_atk, eff.summon_hp), (1, 0, 0))

    def test_rule_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        rules = [p for p in raw["patterns"] if p.get("name") == "直面托维尔"]
        self.assertEqual(len(rules), 1, "直面托维尔规则应恰好一条")
        for text in ("消灭你在本局对战中使用过的每个法力值消耗为（1）的随从。",
                     "召唤两个1/1的随从。"):
            with self.subTest(text=text):
                self.assertIsNone(re.search(rules[0]["regex"], text))


if __name__ == "__main__":
    unittest.main()
