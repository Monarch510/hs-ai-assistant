"""只加生命值的增益（真言术：盾）由表规则解析，不误吃攻击力增益。"""

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model_effects import parse_effect


class HpBuffTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_power_word_shield(self) -> None:
        card = self.db.get("CORE_CS2_004")
        if card is None:
            self.skipTest("卡库里没有 CORE_CS2_004")
        eff = parse_effect(card)
        self.assertEqual(eff.buff_hp, 2)
        self.assertEqual(eff.draw, 1)
        self.assertTrue(eff.known)

    def test_synthetic_hp_buff(self) -> None:
        eff = parse_effect(Card(id="T_HP", name="测试盾", type="SPELL", cost=1,
                                text="使一个随从获得+5生命值。"))
        self.assertEqual(eff.buff_hp, 5)

    def test_attack_buff_not_matched(self) -> None:
        eff = parse_effect(Card(id="T_ATK", name="测试攻", type="SPELL", cost=1,
                                text="使一个随从获得+2攻击力。"))
        self.assertEqual(eff.buff_hp, 0)


if __name__ == "__main__":
    unittest.main()
