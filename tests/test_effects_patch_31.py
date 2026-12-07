"""「污染光明」任务奖励奥秘表规则回归钉子。

TLC_817t2 的「暗影法术」奖励无结算字段，按 0 费空效果处理；
反向用例钉住「神圣/火焰」不会被新规则吃掉。
"""

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model_effects import parse_effect

DB = cards.load()


class CorruptTheLightTest(unittest.TestCase):
    def test_tlc817t2_real_card(self):
        card = DB.get("TLC_817t2")
        if card is None:
            self.skipTest("卡牌库缺 TLC_817t2")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_tlc817t_still_matched_by_old_rule(self):
        card = DB.get("TLC_817t")
        if card is None:
            self.skipTest("卡牌库缺 TLC_817t")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_other_school(self):
        card = Card(id="TEST_FIRE", name="任务", cost=1, card_class="MAGE", type="SPELL",
                    text="任务：施放6个火焰法术。奖励：死亡之触。")
        self.assertNotEqual(parse_effect(card).scope, "none")


if __name__ == "__main__":
    unittest.main()
