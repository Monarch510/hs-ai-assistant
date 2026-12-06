"""本批 4 条待补牌：导通 / 三条卡面缺失。

导通（MEND_505t2）走 data/effects.json 表规则：本局对战中魔网牌减费2点，
按我方手牌减费近似；钉住 known=True、cost_delta_self=-2，反向用例挡住
「下个法术减费」等近似写法。

三条卡面缺失（NOT_IN_DB_X / BE_EVENT_106 / BE_771e）的根因不在解析规则：
本地卡牌缓存是旧快照时，两张真卡不在库、日志里只剩原始 id，state._push_feed →
effect_text known=False → unmodelled 存名字 → append_pending 用 by_name_or_id 查不到，
于是只把 name 写进清单。刷新缓存（python -m hsai cards --update）后 BE_EVENT_106
能解析、BE_771e 是附魔实体；NOT_IN_DB_X 则是人工占位，不在任何卡库。
本测试钉住：刷新后两张真卡不再缺卡面，占位 id 仍查不到，空文本不会凭空算已建模。
"""

from __future__ import annotations

import json
import re
import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.paths import EFFECTS_JSON


class ConduitParseTest(unittest.TestCase):
    """导通：卡面规则命中，known=True，减费数值正确。"""

    TEXT = "在本局对战中，你的魔网牌的法力值消耗减少（2）点。"

    def test_real_card_parses(self) -> None:
        db = cards.load()
        card = db.get("MEND_505t2")
        self.assertIsNotNone(card, "真实卡牌库里应有 MEND_505t2")
        eff = model.parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.cost_delta_self, -2)

    def test_synthetic_card_matches_real_card(self) -> None:
        eff = model.parse_effect(Card(
            id="MEND_505t2", name="导通", cost=0, type="SPELL",
            card_class="MAGE", text=self.TEXT))
        self.assertTrue(eff.known)
        self.assertEqual(eff.cost_delta_self, -2)

    def test_rule_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        names = [p for p in raw["patterns"] if p.get("name") == "导通"]
        self.assertEqual(len(names), 1, "导通规则应恰好一条")
        # 近似但语义不同的文本不该命中
        for text in ("在本回合中，你的下一个法术的法力值消耗减少（2）点。",
                     "使一个随从的法力值消耗减少（2）点。",
                     "在本局对战中，你的随从牌的法力值消耗增加（2）点。"):
            with self.subTest(text=text):
                self.assertIsNone(re.search(names[0]["regex"], text))


class MissingTextCardsTest(unittest.TestCase):
    """卡面缺失的根因是本地卡牌缓存过期，不是解析规则缺口。"""

    MISSING = ("NOT_IN_DB_X", "BE_EVENT_106", "BE_771e")

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_placeholder_not_in_db(self) -> None:
        self.assertIsNone(self.db.by_name_or_id("NOT_IN_DB_X"))

    def test_be_event_106_parses_after_cache_refresh(self) -> None:
        card = self.db.get("BE_EVENT_106")
        if card is None:
            self.skipTest("本地卡牌库还没刷新，BE_EVENT_106 不在库")
        eff = model.parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.mana, 1)

    def test_be_771e_is_enchantment_not_a_card_play(self) -> None:
        card = self.db.get("BE_771e")
        if card is None:
            self.skipTest("本地卡牌库还没刷新，BE_771e 不在库")
        self.assertEqual(card.type, "ENCHANTMENT")

    def test_empty_text_stays_unmodelled(self) -> None:
        for cid in self.MISSING:
            with self.subTest(id=cid):
                eff = model.parse_effect(Card(
                    id=cid, name=cid, type="SPELL", cost=0, text=""))
                self.assertFalse(eff.known, "空卡面不该凭空算成已建模")


if __name__ == "__main__":
    unittest.main()
