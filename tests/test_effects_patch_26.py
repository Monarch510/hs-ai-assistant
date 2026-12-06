"""闪回（TIME_711）补规则。

闪回随机召唤两个 1 费随从；按 1 费标准池随机召唤（与助祭耗材/紫罗兰条令同口径），
连击 +1 攻击力是条件加成不计。
"""

import unittest

from hsai import cards
from hsai.model_effects import parse_effect

DB = cards.load()


def _effect(card_id):
    card = DB.get(card_id)
    if card is None:
        raise unittest.SkipTest("卡牌库缺 %s" % card_id)
    return parse_effect(card)


class FlashbackTest(unittest.TestCase):
    def test_flashback_is_known(self):
        eff = _effect("TIME_711")
        self.assertTrue(eff.known)

    def test_flashback_summons_two_1_2(self):
        eff = _effect("TIME_711")
        self.assertEqual((eff.summon_n, eff.summon_cost), (2, 1))

    def test_text_without_past_wording_does_not_match(self):
        # 少了「来自过去」，不是闪回这张牌，不能靠关键字硬串
        card = cards.Card(
            "T_FLASHBACK_X", "闪回", cost=2, type="SPELL",
            text="随机召唤两个法力值消耗为（1）的随从。连击：并具有+1攻击力。",
        )
        self.assertFalse(parse_effect(card).known)

    def test_missing_text_stays_unmodelled(self):
        card = cards.Card("T_FLASHBACK_Y", "闪回", cost=2, type="SPELL")
        self.assertFalse(parse_effect(card).known)
