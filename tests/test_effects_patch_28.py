"""把本局（21:14:48）待补的牌落进规则引擎。

助祭耗材按 1 费标准池随机召唤两个；灵质的复活数量不可知，只标 known、
不虚构数值——与闪回 / 亡灵腐液同口径。
"""

import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.model_effects import parse_effect

DB = cards.load()


class PendingCardTest(unittest.TestCase):
    def test_cata499_modelled(self):
        card = Card(id="CATA_499", name="助祭耗材", cost=2, type="SPELL",
                    text="当你使用或弃掉本牌时，随机召唤两个法力值消耗为（1）的随从。")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_n, eff.summon_cost), (2, 1))

    def test_cata499_in_db(self):
        card = DB.get("CATA_499")
        self.assertIsNotNone(card)
        self.assertTrue(parse_effect(card).known)

    def test_lingzhi_modelled(self):
        card = DB.get("CAP_805t")
        self.assertIsNotNone(card)
        self.assertTrue(parse_effect(card).known)

    def test_reverse_plain_summon_two(self):
        # 不带「使用或弃掉本牌时」前缀的普通「随机召唤两个…」不该被这条规则吃掉
        card = Card(id="T_X", name="测试法术", cost=3, type="SPELL",
                    text="随机召唤两个法力值消耗为（1）的随从。")
        eff = parse_effect(card)
        self.assertFalse(eff.known)


if __name__ == "__main__":
    unittest.main()
