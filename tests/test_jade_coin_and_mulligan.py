"""玉莲幸运币/艾雅效果落地，以及只能解传说随从的起手降分。"""

import unittest

from hsai import cards
from hsai.model_effects import parse_effect
from hsai.model_units import Board, SideState
from hsai.policy_plan import plan_turn


class JadeAndMulliganTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _card(self, name: str):
        card = self.db.by_name_or_id(name)
        if card is None:
            self.skipTest(f"卡库里没有 {name}")
        return card

    def test_jade_coin_parses(self) -> None:
        eff = parse_effect(self._card("玉莲幸运币"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.mana, 1)
        self.assertEqual(eff.summon_atk, 1)
        self.assertEqual(eff.summon_hp, 1)
        self.assertEqual(eff.summon_count, 1)

    def test_aia_grants_three(self) -> None:
        eff = parse_effect(self._card("艾雅，玉莲帮主"))
        self.assertEqual(eff.draw, 3)
        self.assertTrue(eff.known)

    def test_plan_prefers_jade_coin(self) -> None:
        me = SideState(hero_hp=23, mana=2, max_mana=2, hero_class="ROGUE",
                       hand=[self._card("玉莲幸运币"), self._card("玉莲幸运币"),
                             self._card("艾雅，玉莲帮主"), self._card("蟊贼脏鼠")])
        board = Board(sides=[me, SideState(hero_hp=30)], cards=self.db)
        p = plan_turn(board, self.db, side=0, steps=3)
        self.assertTrue(p["plan"])
        self.assertIn("玉莲幸运币", p["plan"][0]["desc"])
        self.assertGreater(p["gain"], 0)

    def test_legendary_removal_tossed(self) -> None:
        from hsai import mulligan
        hand = [self._card(n) for n in ("迦罗娜的奋战", "暮光祭礼", "古神的眼线", "伺机待发")]
        verdicts = {e["name"]: e for e in mulligan.advise(hand, cards=self.db, opp_class="SHAMAN")}
        self.assertEqual(verdicts["迦罗娜的奋战"]["action"], "toss")
        self.assertEqual(verdicts["暮光祭礼"]["action"], "keep")
        # 转生写的是「非传说」，不能被这条惩罚误伤
        rebirth = mulligan.advise([self._card("WON_335")], cards=self.db, opp_class="SHAMAN")[0]
        self.assertEqual(rebirth["action"], "keep")


if __name__ == "__main__":
    unittest.main()
