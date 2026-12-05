"""留牌建议必须按手牌顺序排队，不能按分数顺序。

四扇留牌小窗是「一张牌一扇、横着排在它上面那张牌的正下方」，
所以 suggestions 的顺序必须跟手牌从左到右一致；mulligan.advise 是按分数
降序返回的（那份顺序给命令行/摘要用），直接拿去画就会四扇窗和牌对不上。
"""

from __future__ import annotations

import unittest

from hsai.advisor import _by_hand_order
from hsai.cards import Card


def _card(cid: str, name: str, cost: int) -> Card:
    return Card(id=cid, name=name, cost=cost)


def _row(cid: str, name: str, score: int) -> dict:
    return {"id": cid, "name": name, "cost": 1, "action": "keep",
            "score": score, "reason": ""}


class HandOrderTest(unittest.TestCase):
    def test_advice_follows_hand_order_not_score_order(self) -> None:
        # 手牌从左到右：暴风雪、寒冰箭；advise 按分数返回寒冰箭在前。
        hand = [_card("BLIZZARD", "暴风雪", 6), _card("FROSTBOLT", "寒冰箭", 2)]
        rows = [_row("FROSTBOLT", "寒冰箭", 91), _row("BLIZZARD", "暴风雪", 18)]
        names = [r["name"] for r in _by_hand_order(hand, rows)]
        self.assertEqual(names, ["暴风雪", "寒冰箭"])

    def test_duplicates_pair_in_original_relative_order(self) -> None:
        # 两张同名牌：advise 里高分那张在前，配回手牌时保持这个先后。
        hand = [_card("FROSTBOLT", "寒冰箭", 2), _card("FROSTBOLT", "寒冰箭", 2)]
        rows = [_row("FROSTBOLT", "寒冰箭", 91), _row("FROSTBOLT", "寒冰箭", 80)]
        scores = [r["score"] for r in _by_hand_order(hand, rows)]
        self.assertEqual(scores, [91, 80])

    def test_one_entry_per_card(self) -> None:
        hand = [_card("A", "甲", 1), _card("B", "乙", 2), _card("C", "丙", 3)]
        rows = [_row("C", "丙", 90), _row("A", "甲", 70), _row("B", "乙", 50)]
        out = _by_hand_order(hand, rows)
        self.assertEqual([r["name"] for r in out], ["甲", "乙", "丙"])

    def test_unmatched_card_is_skipped_not_faked(self) -> None:
        # 真跑 advise 不会缺条目；万一缺了宁可少一扇窗，也不要编一条假结论。
        hand = [_card("A", "甲", 1), _card("B", "乙", 2)]
        rows = [_row("A", "甲", 70)]
        self.assertEqual([r["name"] for r in _by_hand_order(hand, rows)], ["甲"])


if __name__ == "__main__":
    unittest.main()
