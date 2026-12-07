"""「走进失落之城」任务牌表规则回归钉子。

存活回合任务无结算字段，按空效果处理；反向用例钉住没有「任务：」前缀的
文本不被新规则吃掉，以及 TLC_817 旧规则仍生效。
"""

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model_effects import parse_effect

DB = cards.load()


class IntoTheLostCityTest(unittest.TestCase):
    def test_tlc602_real_card(self):
        card = DB.get("TLC_602")
        if card is None:
            self.skipTest("卡牌库缺 TLC_602")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_reverse_without_task_prefix(self):
        card = Card(id="TEST_SURVIVE", name="存活", cost=1, card_class="MAGE", type="SPELL",
                    text="存活10个回合。奖励：某某。")
        self.assertNotEqual(parse_effect(card).scope, "none")

    def test_tlc817_still_matched(self):
        card = DB.get("TLC_817")
        if card is None:
            self.skipTest("卡牌库缺 TLC_817")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
