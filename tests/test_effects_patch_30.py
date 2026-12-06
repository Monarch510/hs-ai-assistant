"""死亡之翼抉择衍生「倾覆 / 奴役」两条表规则的回归钉子。

奴役真实卡面在「五张」和「传说龙牌」间有换行，正则用 \\s* 兼容；
反向用例钉住锚点，别把「最低血」「牌堆」的近似牌也吃掉。
"""

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model_effects import parse_effect

DB = cards.load()


class DeathwingDerivativeTest(unittest.TestCase):
    def test_real_cards(self):
        for cid in ("CATA_190t11", "CATA_190t13"):
            if DB.get(cid) is None:
                self.skipTest("卡牌库缺 %s" % cid)
        overturn = parse_effect(DB.get("CATA_190t11"))
        self.assertTrue(overturn.known)
        self.assertTrue(overturn.destroy)
        self.assertEqual(overturn.scope, "target")
        enslave = parse_effect(DB.get("CATA_190t13"))
        self.assertTrue(enslave.known)
        self.assertEqual(enslave.scope, "none")

    def test_synthetic_overturn(self):
        card = Card(id="X", name="倾覆", cost=0, card_class="NEUTRAL", type="SPELL",
                    text="消灭生命值最高的敌方随从。")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertTrue(eff.destroy)
        self.assertEqual(eff.scope, "target")

    def test_reverse_lowest_hp(self):
        card = Card(id="X", name="倾覆", cost=0, card_class="NEUTRAL", type="SPELL",
                    text="消灭生命值最低的敌方随从。")
        self.assertFalse(parse_effect(card).destroy)

    def test_reverse_deck(self):
        card = Card(id="X", name="奴役", cost=0, card_class="NEUTRAL", type="SPELL",
                    text="随机将五张传说龙牌洗入你的牌堆，其法力值消耗为（1）点。")
        self.assertNotEqual(parse_effect(card).scope, "none")


if __name__ == "__main__":
    unittest.main()
