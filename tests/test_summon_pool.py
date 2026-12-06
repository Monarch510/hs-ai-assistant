"""按费用从真实卡池随机召唤：抽得到真牌，抽不到回落占位。"""

from __future__ import annotations

import random
import unittest

from hsai import cards
from hsai.cards import Card, CardDB
from hsai.model import Board, SideState
from hsai.model_effects import parse_effect
from hsai.model_units import summon_random_minion
from hsai.policy_actions import Action, apply_action


class SummonRandomMinionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_cost6_pool_draws_real_cards(self) -> None:
        rng = random.Random(0)
        for _ in range(5):
            unit = summon_random_minion(6, self.db, rng=rng)
            self.assertIsNotNone(unit)
            card = self.db.get(unit.card_id)
            self.assertIsNotNone(card)
            self.assertEqual(card.type, "MINION")
            self.assertTrue(card.collectible)
            self.assertEqual(card.cost, 6)
            self.assertIn(card.set, cards.STANDARD_SETS)
            self.assertEqual((unit.atk, unit.hp), (card.atk, card.health))
            self.assertEqual(unit.attacks_left, 0)

    def test_standard_pool_only_draws_standard_sets(self) -> None:
        rng = random.Random(0)
        for _ in range(20):
            unit = summon_random_minion(6, self.db, rng=rng)
            self.assertIsNotNone(unit)
            self.assertIn(self.db.get(unit.card_id).set, cards.STANDARD_SETS)

    def test_non_standard_card_excluded_from_pool(self) -> None:
        # 用一个确定在老扩展里的可收藏随从，避免靠种子碰运气
        old = self.db.get("RLK_Prologue_ULD_145")  # ULDUM，1 费随从
        self.assertIsNotNone(old)
        self.assertNotIn(old.set, cards.STANDARD_SETS)
        pool_ids = {c.id for c in self.db.standard_pool_by_cost(old.cost)}
        self.assertNotIn(old.id, pool_ids)

    def test_mechanics_mapping(self) -> None:
        # 固定牌 + 固定 rng：直接验关键词映射，不靠种子碰运气
        card = Card(id="TEST_TAUNT", name="嘲讽牌", cost=1, type="MINION",
                    set="CORE", atk=1, health=3,
                    mechanics=("TAUNT", "DIVINE_SHIELD", "CHARGE", "RUSH",
                               "REBORN", "WINDFURY", "LIFESTEAL", "POISONOUS"))
        db = CardDB([card])

        class FixedRng:
            def choice(self, pool):
                return pool[0]

        unit = summon_random_minion(1, db, rng=FixedRng())
        self.assertIsNotNone(unit)
        for field in ("taunt", "divine", "charge", "rush", "reborn",
                      "windfury", "lifesteal", "poisonous"):
            with self.subTest(field=field):
                self.assertIs(getattr(unit, field), True)

    def test_empty_pool_returns_none(self) -> None:
        self.assertIsNone(summon_random_minion(99, self.db, rng=random.Random(0)))


class SummonByCostRuleTest(unittest.TestCase):
    """按费用召唤的四条表规则：占位身材改成走标准池。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_parse_effects(self) -> None:
        cases = (
            ("MEND_502", 1, 4, []),
            ("CATA_499", 2, 1, []),
            ("TIME_711", 2, 1, []),
        )
        for cid, n, cost, costs in cases:
            with self.subTest(card=cid):
                eff = parse_effect(self.db.get(cid))
                self.assertEqual((eff.summon_n, eff.summon_cost, eff.summon_costs),
                                 (n, cost, costs))
        eff = parse_effect(self.db.get("CATA_569"))
        self.assertEqual(eff.summon_costs, [3, 2, 1])

    def test_cata499_summons_two_cost1_minions(self) -> None:
        card = self.db.get("CATA_499")
        me = SideState(mana=2, hand=[card])
        board = Board([me, SideState()], cards=self.db)
        after = apply_action(board, 0, Action("play", card_idx=0), self.db)
        summoned = [u for u in after.sides[0].board if u.alive]
        self.assertEqual(len(summoned), 2)
        for unit in summoned:
            self.assertNotEqual(unit.card_id, "")
            self.assertEqual(self.db.get(unit.card_id).cost, 1)

    def test_cata569_summons_one_each_of_costs_123(self) -> None:
        card = self.db.get("CATA_569")
        me = SideState(mana=4, hand=[card])
        board = Board([me, SideState()], cards=self.db)
        after = apply_action(board, 0, Action("play", card_idx=0), self.db)
        summoned = [u for u in after.sides[0].board if u.alive]
        self.assertEqual(len(summoned), 3)
        self.assertEqual({self.db.get(u.card_id).cost for u in summoned}, {1, 2, 3})


class SummonPoolEndToEndTest(unittest.TestCase):
    def test_be781t9_summons_two_real_minions(self) -> None:
        db = cards.load()
        card = db.get("BE_781")
        self.assertIsNotNone(card)
        # 邪术 2：抽到 T9 变体（召唤两个 6 费随从）
        me = SideState(mana=7, hand=[card], last_rune={"unholy": 2})
        foe = SideState()
        board = Board([me, foe], cards=db)
        after = apply_action(board, 0, Action("play", card_idx=0), db)
        # 打出的 BE_781 本体也在场上，召唤物是另外两个
        summoned = [u for u in after.sides[0].board
                    if u.alive and u.card_id != "BE_781"]
        self.assertEqual(len(summoned), 2)
        for unit in summoned:
            self.assertNotEqual(unit.card_id, "")
            self.assertIsNotNone(db.get(unit.card_id))


if __name__ == "__main__":
    unittest.main()
