"""按费用从真实卡池随机召唤：抽得到真牌，抽不到回落占位。"""

from __future__ import annotations

import random
import re
import unittest

from hsai import cards
from hsai.cards import Card, CardDB
from hsai.model import Board, SideState, Unit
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
            ("MEND_502", 1, 6, [6]),  # 卡面括号里就是 6，单费句同时写进 summon_costs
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

    def test_summon_cost_follows_card_text(self) -> None:
        """断言不变量而不是快照：卡面一改这里应该跟着变。"""
        for cid in ("MEND_502", "CATA_499", "TIME_711"):
            card = self.db.get(cid)
            with self.subTest(card=cid):
                face = re.search(r"法力值消耗为（(\d+)）的随从", card.text)
                self.assertIsNotNone(face, "卡面应写清召唤随从的费用")
                self.assertEqual(parse_effect(card).summon_cost, int(face.group(1)))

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


class BoardCapTest(unittest.TestCase):
    """随从位上限 7：召唤、放置、巨型附属物三条路都不能越界。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def _board_with(self, n: int, **kw) -> Board:
        me = SideState(mana=10, max_mana=10, **kw)
        for i in range(n):
            me.board.append(Unit("", f"占位{i}", 1, 1))
        return Board([me, SideState(hero_hp=30)], 9, 0, cards=self.db)

    def _alive(self, board: Board) -> list[Unit]:
        return [u for u in board.sides[0].board if u.alive]

    def test_weapon_summon_stops_at_board_cap(self) -> None:
        """BE_349「攻击后召唤两个」：满场时多出来的召唤物直接丢掉。"""
        card = self.db.get("BE_349")
        me_board = self._board_with(7, hand=[])
        me_board.sides[0].weapon = Unit("BE_349", card.name, 2, 3)
        me_board.sides[0].hero_attacks_left = 1
        after = apply_action(me_board, 0, Action("hero_attack", target="enemy_hero"), self.db)
        self.assertLessEqual(len(self._alive(after)), 7)

    def test_gigantic_appendages_stop_at_board_cap(self) -> None:
        """CATA_139「巨型+4」：场上已有 6 个时，只有 1 个附属物落得下。"""
        card = self.db.get("CATA_139")
        board = self._board_with(6, hand=[card])
        after = apply_action(board, 0, Action("play", card_idx=0), self.db)
        self.assertLessEqual(len(self._alive(after)), 7)

    def test_minion_on_full_board_pays_nothing(self) -> None:
        """满场时手牌随从落不了地，就不能扣费、不能让牌凭空消失。"""
        minion = Card(id="T_MINION", name="测试随从", cost=3, type="MINION", atk=2, health=2)
        db = CardDB([minion])
        me = SideState(mana=10, max_mana=10, hand=[minion])
        for i in range(7):
            me.board.append(Unit("", f"占位{i}", 1, 1))
        board = Board([me, SideState()], 9, 0, cards=db)
        after = apply_action(board, 0, Action("play", card_idx=0), db)
        self.assertEqual(len(self._alive(after)), 7)
        self.assertEqual(after.sides[0].mana, 10, "满场不出牌就不该扣费")
        self.assertEqual(len(after.sides[0].hand), 1, "牌也不该消失")

    def test_deathrattle_summons_stop_at_board_cap(self) -> None:
        """亡语召唤也要查上限：尸体先移除，场上 6 个时召 2 个不能到 8。"""
        dr = Card(id="T_DR_TWO", name="亡语双召", cost=1, type="MINION",
                  text="亡语：召唤两个1/1的随从")
        db = CardDB([dr])
        me = SideState(hero_hp=30, mana=10, max_mana=10)
        for i in range(6):
            me.board.append(Unit("", f"占位{i}", 1, 1))
        doomed = Unit("T_DR_TWO", dr.name, 1, 1)
        me.board.append(doomed)
        board = Board([me, SideState(hero_hp=30)], 9, 0, cards=db)
        board.damage_unit(me, doomed, 99)
        self.assertEqual(len(self._alive(board)), 7, "6 个占位 + 1 个召唤物就到顶")

    def test_steal_stops_at_board_cap(self) -> None:
        """夺取控制权查的是目的地（我方）场面：满场塞不进来，也不能白扣对面一个。"""
        card = Card(id="T_STEAL", name="夺心者", cost=1, type="MINION",
                    text="夺取一个敌方随从的控制权")
        db = CardDB([card])
        me = SideState(hero_hp=30, mana=10, max_mana=10)
        for i in range(7):
            me.board.append(Unit("", f"占位{i}", 1, 1))
        foe = SideState(hero_hp=30)
        prey = Unit("", "对面临阵", 1, 1)
        foe.board.append(prey)
        board = Board([me, foe], 9, 0, cards=db)
        board.apply_effect(parse_effect(card), me, None)
        self.assertEqual(len(self._alive(board)), 7)
        self.assertIn(prey, foe.board, "满场时夺取不成立，对面随从要留下")


if __name__ == "__main__":
    unittest.main()
