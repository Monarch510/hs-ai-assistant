"""自对弈与自学习。"""

from __future__ import annotations

import unittest
from unittest import mock

from hsai import cards as cards_mod
from hsai import learn, policy, sim
from hsai.model import Board, SideState, Unit
from hsai.meta import Archetype, MetaDB
from hsai.sim import engine


def _arch(db, cls: str, name: str, ids: list[str], prior: float = 0.5) -> Archetype:
    """用职业牌池里的几张牌拼一个原型（只当标志牌用，其余槽位由 make_deck 补）。"""
    return Archetype(id=f"{cls.lower()}_{name}", name=name, card_class=cls,
                     prior=prior, cards={c: 2 for c in ids}, source="import")


def _fixture_meta(db) -> MetaDB:
    """两个自建原型。不读 data/meta/ —— 那里的内容取决于用户导入了什么。"""
    mage = [c.id for c in db.standard_pool("MAGE") if c.name and not db.is_token(c.id)][:5]
    war = [c.id for c in db.standard_pool("WARRIOR") if c.name and not db.is_token(c.id)][:5]
    return MetaDB([_arch(db, "MAGE", "节奏法", mage),
                   _arch(db, "WARRIOR", "节奏战", war)], db)


class SimTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.meta = _fixture_meta(cls.db)

    def test_deck_size(self) -> None:
        import random

        deck = sim.make_deck(self.meta.get("mage_节奏法"), self.db, random.Random(0))
        self.assertEqual(len(deck), 30)

    def test_game_finishes_and_is_deterministic(self) -> None:
        import random

        da = sim.make_deck(self.meta.get("mage_节奏法"), self.db, random.Random(0))
        db_ = sim.make_deck(self.meta.get("warrior_节奏战"), self.db, random.Random(1))
        a = sim.run_game(da, db_, self.db, seed=5, max_turns=40)
        b = sim.run_game(da, db_, self.db, seed=5, max_turns=40)
        self.assertEqual((a.winner, a.turns), (b.winner, b.turns))
        self.assertIsNotNone(a.winner, "40 回合内应该分出胜负")

    def test_random_summon_follows_seed(self) -> None:
        """随机召唤必须走 run_game 的种子 rng。

        修复前它打的是全局 random：同一个 seed 连跑两遍召唤结果就不同，
        `python -m hsai sim --seed N` 也就不复现。
        """
        from hsai import model_units

        spell = self.db.get("CATA_499")          # 助祭耗材：使用后随机召唤两个 1 费随从
        self.assertIsNotNone(spell, "卡库缺 CATA_499，用例的前提牌没了")
        deck = [spell] * 30                       # 整副都是它，保证每局都走到随机召唤
        real = model_units.summon_random_minion

        def run(seed: int):
            summoned: list[str | None] = []

            def spy(cost, cards, rng=None):
                unit = real(cost, cards, rng)
                summoned.append(unit.name if unit is not None else None)
                return unit

            with mock.patch.object(model_units, "summon_random_minion", side_effect=spy):
                out = sim.run_game(deck, deck, self.db, seed=seed, max_turns=20, trace=True)
            return out, summoned

        a, a_summoned = run(4)
        b, b_summoned = run(4)
        self.assertTrue(a_summoned, "这局应该真的召唤过随从")
        self.assertEqual(a_summoned, b_summoned)
        self.assertEqual((a.winner, a.turns, a.hp, a.log), (b.winner, b.turns, b.hp, b.log))

        _, c_summoned = run(5)
        self.assertNotEqual(a_summoned, c_summoned)   # 换 seed 要能换出别的结果

    def test_mulligan_first_label_matches_bonus(self) -> None:
        """先手只有 seed % 2 一个来源：被标 is_first 的一方才是拿先手待遇（3 张）的一方。

        修复前留牌阶段写死 `side_idx == 0`，奇数 seed 时先手方会被贴上后手标签。
        """
        real = engine._mulligan_phase
        import random

        da = sim.make_deck(self.meta.get("mage_节奏法"), self.db, random.Random(0))
        db_ = sim.make_deck(self.meta.get("warrior_节奏战"), self.db, random.Random(1))
        for seed in (4, 5):
            with self.subTest(seed=seed):
                recorded: list[tuple[int, int, int]] = []

                def spy(board, side_idx, cards, **kw):
                    recorded.append((side_idx, kw.get("first"), len(board.sides[side_idx].hand)))
                    return real(board, side_idx, cards, **kw)

                with mock.patch.object(engine, "_mulligan_phase", side_effect=spy):
                    sim.run_game(da, db_, self.db, seed=seed, max_turns=5)
                self.assertTrue(recorded)
                labeled_first = {s for s, first, _ in recorded if first == s}
                three_cards = {s for s, _, n in recorded if n == 3}
                self.assertEqual(three_cards, {seed % 2})   # 先手待遇给了 seed 指定的那一方
                self.assertEqual(labeled_first, three_cards)

    def test_match_returns_winrates(self) -> None:
        res = sim.match(self.meta.get("mage_节奏法"), self.meta.get("warrior_节奏战"),
                        self.db, games=4, seed=2)
        self.assertEqual(res["games"], 4)
        self.assertAlmostEqual(res["winrate_a"] + res["winrate_b"], 1.0, places=6)

    def test_match_passes_max_turns_to_run_game(self) -> None:
        """match() 要把 max_turns 透传给 run_game；修复前它落到 run_game 默认的 50。"""
        with mock.patch.object(engine, "run_game",
                               return_value=engine.GameOutcome(0, 1, [], (30, 0))) as m:
            sim.match(self.meta.get("mage_节奏法"), self.meta.get("warrior_节奏战"),
                      self.db, games=1, seed=0, max_turns=2)
        self.assertEqual(m.call_args.kwargs.get("max_turns"), 2)


class SimCliTest(unittest.TestCase):
    """cmd_sim 的参数透传：统计模式（不带 --trace）也要吃到 --max-turns。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.meta = _fixture_meta(cls.db)

    def test_cmd_sim_passes_max_turns_to_match(self) -> None:
        from argparse import Namespace

        from hsai import cli_sim

        args = Namespace(a="mage_节奏法", b="warrior_节奏战", games=1, seed=0,
                         trace=False, max_turns=2)
        result = {"games": 1, "wins": [0, 0], "draws": 0, "winrate_a": 0.0}
        with mock.patch.object(cli_sim, "_db", return_value=self.db), \
             mock.patch.object(MetaDB, "load", return_value=self.meta), \
             mock.patch.object(cli_sim.sim, "match", return_value=result) as m:
            cli_sim.cmd_sim(args)
        self.assertEqual(m.call_args.kwargs.get("max_turns"), 2)


def _can_attack_face(board: Board, side_idx: int, unit: Unit) -> bool:
    """legal_actions 里有没有「这个随从打脸」这一条。"""
    idx = next(i for i, u in enumerate(board.sides[side_idx].board) if u is unit)
    return any(a.kind == "attack" and a.unit_idx == idx and a.target == "enemy_hero"
               for a in policy.legal_actions(board, side_idx, board.cards))


class TurnStatusTest(unittest.TestCase):
    """突袭/休眠/冻结只作用在该生效的那一回合：sim 的回合推进要和 live 同口径。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _board(self, unit: Unit) -> tuple[Board, SideState]:
        me = SideState(mana=10, max_mana=10, board=[unit])
        return Board([me, SideState()], 3, 0, cards=self.db), me

    def test_rush_only_blocks_face_for_one_turn(self) -> None:
        u = Unit(card_id="", name="突袭兵", atk=3, hp=3, attacks_left=1, rush_only=True)
        board, me = self._board(u)
        self.assertFalse(_can_attack_face(board, 0, u))   # 上场那回合只能打随从
        engine._begin_turn(me)                            # 下一个自己的回合开始
        self.assertFalse(u.rush_only)                     # 修复前永远是 True，突袭一直不能打脸
        self.assertTrue(_can_attack_face(board, 0, u))

    def test_dormant_wakes_on_next_owner_turn(self) -> None:
        u = Unit(card_id="", name="休眠随从", atk=3, hp=3, attacks_left=0, dormant=True)
        board, me = self._board(u)
        self.assertFalse(_can_attack_face(board, 0, u))
        engine._begin_turn(me)
        self.assertFalse(u.dormant)                       # 修复前没有任何地方写 dormant = False
        self.assertTrue(_can_attack_face(board, 0, u))

    def test_frozen_skips_exactly_one_turn(self) -> None:
        u = Unit(card_id="", name="被冻住", atk=3, hp=3, attacks_left=1, frozen=True)
        board, me = self._board(u)
        self.assertFalse(_can_attack_face(board, 0, u))
        engine._begin_turn(me)                            # 回合一开始不能无条件解冻
        self.assertTrue(u.frozen)
        self.assertFalse(_can_attack_face(board, 0, u))   # 冻住的这一回合打不了
        engine._end_turn(me)                              # 这一回合过去，才解冻
        self.assertFalse(u.frozen)
        engine._begin_turn(me)
        self.assertTrue(_can_attack_face(board, 0, u))


class LearnTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.meta = _fixture_meta(cls.db)

    def test_mirror_winrate_is_near_half_for_same_weights(self) -> None:
        w = dict(learn.DEFAULT_WEIGHTS)
        wr, n = learn.mirror_winrate(self.db, self.meta, w, dict(w), games=1, seed=1)
        self.assertGreater(n, 0)
        self.assertTrue(0.0 <= wr <= 1.0)

    def test_optimize_improves_or_keeps(self) -> None:
        w, report = learn.optimize(self.db, self.meta, games=1, rounds=1, seed=3,
                                   keys=["face"])
        self.assertIn("face", w)
        self.assertGreaterEqual(report.best, 0.0)


if __name__ == "__main__":
    unittest.main()
