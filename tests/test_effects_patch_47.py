"""工作单待补牌：毒液喷吐（进化）/青玉守卫，按表驱动规则建模。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import parse_effect


class Patch47Test(unittest.TestCase):
    def test_venomous_spit(self) -> None:
        eff = parse_effect(cards.load().get("UNG_999t13"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_jade_warden(self) -> None:
        eff = parse_effect(cards.load().get("JAIL_474"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.draw, 2)

    def test_reverse_poison_with_draw(self) -> None:
        card = Card("T_POISON2", "剧毒喷雾", 2, "ROGUE", "SPELL",
                    text="剧毒。抽一张牌。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.scope, "none")

    def test_reverse_get_one(self) -> None:
        card = Card("T_GET1", "获取一张", 3, "ROGUE", "SPELL",
                    text="随机获取一张法力值消耗为（8）的随从牌。")
        eff = parse_effect(card)
        self.assertNotEqual(eff.draw, 2)


if __name__ == "__main__":
    unittest.main()
