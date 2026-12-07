"""兆示：每方每局一个计数，衍生随从的发现费用按次数升档。"""

from __future__ import annotations

import unittest

from hsai import cards, state
from hsai.cards import Card
from hsai.model_effects import parse_effect, zhaoshi_cost
from hsai.state_types import Entity, ZONE_HAND, ZONE_PLAY


class ZhaoshiCostTest(unittest.TestCase):
    def test_tiers(self) -> None:
        for count, expected in ((0, 2), (1, 2), (2, 4), (3, 4), (4, 8), (9, 8)):
            with self.subTest(count=count):
                self.assertEqual(zhaoshi_cost(count), expected)


class ZhaoshiParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_real_tokens(self) -> None:
        for cid in ("CATA_780t", "CATA_155t"):
            with self.subTest(cid=cid):
                card = self.db.get(cid)
                if card is None:
                    self.skipTest(f"卡库里没有 {cid}")
                eff = parse_effect(card)
                self.assertEqual(eff.discover, 1)
                self.assertEqual(eff.discover_cost, 2)
                self.assertIs(eff.zhaoshi_tier, True)
                self.assertTrue(eff.known)

    def test_non_zhaoshi_not_matched(self) -> None:
        card = Card("T_OTHER", "别的牌", 2, "NEUTRAL", "MINION",
                    text="被召唤时，随机获取一张消耗为（3）的法术牌。")
        eff = parse_effect(card)
        self.assertEqual(eff.discover_cost, 0)
        self.assertFalse(eff.zhaoshi_tier)


class ZhaoshiStateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = cards.load()
        self.st = state.GameState(self.db)
        self.st.our_id = 1
        self.st.opp_id = 2
        self.st.turn = 2

    def _play(self, eid: int, ctrl: int, card_id: str) -> None:
        e = Entity(id=eid, card_id=card_id, controller=ctrl, zone=ZONE_PLAY)
        self.st.entities[eid] = e
        self.st._on_zone_change(e, ZONE_HAND, ZONE_PLAY)

    def test_count_only_zhaoshi_cards(self) -> None:
        self._play(60, self.st.our_id, "CATA_497")
        self.assertEqual(self.st.zhaoshi["our"], 1)
        self._play(61, self.st.our_id, "CORE_CS2_108")
        self.assertEqual(self.st.zhaoshi["our"], 1)

    def test_opponent_count_separate(self) -> None:
        self._play(62, self.st.opp_id, "CATA_497")
        self.assertEqual(self.st.zhaoshi["opp"], 1)
        self.assertEqual(self.st.zhaoshi["our"], 0)


class DiscoverCreditTierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _credit(self, count: int) -> float:
        from hsai.model_units import Board, SideState
        from hsai.policy_actions import Action
        from hsai.policy_plan import _discover_credit
        card = self.db.get("CATA_780t")
        if card is None:
            self.skipTest("卡库里没有 CATA_780t")
        me = SideState(hero_hp=30, mana=3, max_mana=3)
        me.hand = [card]
        me.zhaoshi_count = count
        other = SideState(hero_hp=30, mana=0, max_mana=0)
        board = Board(sides=[me, other])
        act = Action("play", 0, "打出 奥妮克希亚的士兵（2费 1/1）")
        return _discover_credit(board, act, 0, None)

    def test_tier_scales_credit(self) -> None:
        base = self._credit(0)
        mid = self._credit(2)
        top = self._credit(4)
        self.assertGreater(base, 0)
        self.assertAlmostEqual(mid, base * 2, places=4)
        self.assertAlmostEqual(top, base * 4, places=4)


class HealthPayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _board(self, hero_hp: int):
        import dataclasses
        from hsai.model_units import Board, SideState
        token = self.db.get("CATA_780t")
        if token is None:
            self.skipTest("卡库里没有 CATA_780t")
        # 衍生牌才带生命值付费标记；真卡本体没有
        me = SideState(hero_hp=hero_hp, mana=2, max_mana=2)
        me.hand = [dataclasses.replace(token, cost=2, costs_health=True)]
        me.zhaoshi_count = 1
        foe = SideState(hero_hp=30, mana=0, max_mana=0)
        return Board(sides=[me, foe])

    def test_play_pays_health_and_grants_next_tier(self) -> None:
        from hsai.policy_actions import apply_action, legal_actions
        board = self._board(30)
        acts = [a for a in legal_actions(board, 0, self.db)
                if a.kind == "play" and a.pays_health > 0 and a.cost == 0]
        self.assertTrue(acts)
        self.assertIn("生命", acts[0].desc)
        self.assertNotIn("0费", acts[0].desc)
        pay = acts[0].pays_health
        nb = apply_action(board, 0, acts[0], self.db)
        self.assertEqual(nb.sides[0].mana, 2)
        self.assertEqual(nb.sides[0].hero_hp, 30 - pay)
        granted = [h for h in nb.sides[0].hand if h is not None and getattr(h, "costs_health", False)]
        self.assertEqual(len(granted), 1)
        self.assertEqual(granted[0].cost, 4)

    def test_no_lethal_health_payment(self) -> None:
        from hsai.policy_actions import legal_actions
        board = self._board(2)
        plays = [a for a in legal_actions(board, 0, self.db)
                 if a.kind == "play" and a.pays_health > 0]
        self.assertFalse(plays)


if __name__ == "__main__":
    unittest.main()
