"""符文计数（戈霍恩偷血 / 腐臭吞噬者变形）与传说牌条件减费。

这三条都来自具体对局：符文数只在「打出带符文的牌」时累计且不能算自身；
条件费用要同时认传说随从、传说武器、任务牌，普通法术不该被误减。
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from hsai import cards
from hsai.cards import Card, CardDB, _from_row, _parse_card, _to_row
from hsai.model import Board, SideState, Unit, parse_effect
from hsai.model_effects import devourer_variant_id
from hsai.policy_actions import Action, apply_action, effective_cost
from hsai.powerlog import Event
from hsai.state import Entity, GameState, T_ZONE, ZONE_HAND, ZONE_PLAY

ROOT = Path(__file__).resolve().parent.parent


class CardRuneCostTest(unittest.TestCase):
    def test_parse_card_rune_cost(self) -> None:
        raw = {"id": "TEST_001", "name": "符文牌", "cost": 3,
               "runeCost": {"blood": 2, "frost": 0, "unholy": 1}}
        card = _parse_card(raw)
        self.assertEqual(card.rune_cost, {"blood": 2, "frost": 0, "unholy": 1})

    def test_old_row_without_rune_cost(self) -> None:
        old = _parse_card({"id": "TEST_002", "name": "旧牌"})
        row = _to_row(old)
        row = row[:len(row) - 1]       # 旧缓存缺最后一列
        card = _from_row(row)
        self.assertEqual(card.rune_cost, {})

    def test_roundtrip_preserves_rune_cost(self) -> None:
        card = _parse_card({"id": "TEST_003", "name": "牌",
                            "runeCost": {"blood": 1, "frost": 2, "unholy": 0}})
        self.assertEqual(_from_row(_to_row(card)).rune_cost, card.rune_cost)


class StateRuneTest(unittest.TestCase):
    def setUp(self) -> None:
        # 用带 runeCost 的合成卡，避免测试依赖缓存是否已刷新
        self.card = Card(id="RUNE_TEST", name="符文牌", cost=3, type="MINION",
                         rune_cost={"blood": 2, "frost": 0, "unholy": 1})
        self.db = CardDB([self.card])
        self.st = GameState(self.db)
        self.st.our_id, self.st.opp_id = 1, 2

    def test_play_accumulates_and_reset_clears(self) -> None:
        # 走真实的 tag_change 路径：_on_zone_change 只在实体 zone 变化时记流水
        self.st.entities[101] = Entity(
            id=101, card_id=self.card.id, controller=1, zone=ZONE_HAND,
            tags={T_ZONE: ZONE_HAND})
        self.st.apply(Event(
            "tag_change",
            {"tag": T_ZONE, "entity": 101, "value": ZONE_PLAY},
            ""))
        self.assertEqual(self.st.runes_played["blood"], 2)
        self.assertEqual(self.st.runes_played["unholy"], 1)
        self.assertEqual(self.st.last_rune, {"blood": 2, "frost": 0, "unholy": 1})

        self.st.reset()
        self.assertEqual(self.st.runes_played, {"blood": 0, "frost": 0, "unholy": 0})
        self.assertEqual(self.st.last_rune, {})


class GhoonTest(unittest.TestCase):
    def test_parse_effect(self) -> None:
        card = cards.load().get("BE_287")
        self.assertIsNotNone(card)
        eff = parse_effect(card)
        self.assertEqual(eff.steal_hp_base, 6)
        self.assertEqual(eff.steal_hp_per_blood, 1)
        self.assertTrue(eff.known)

    def test_apply_steal_18(self) -> None:
        board = Board([SideState(hero_hp=20), SideState(hero_hp=30)])
        low = Unit(card_id="x", name="低血随从", atk=1, hp=3)
        board.sides[1].board.append(low)
        eff = parse_effect(Card(
            id="BE_287", name="戈霍恩", cost=8, type="MINION",
            text="从生命值最低的敌人处偷取总计6点生命值。你每使用一个鲜血符文都会提高。"))
        board.sides[0].blood_runes = 12
        board.apply_effect(eff, board.sides[0], None)
        self.assertFalse(low.alive)
        self.assertEqual(board.sides[1].hero_hp, 30)   # 只打最低血随从，脸没掉
        self.assertEqual(board.sides[0].hero_hp, 30)   # 20 + 18，封顶 30


class MedivhCostTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = cards.load()
        self.card = self.db.get("CATA_308")
        self.assertIsNotNone(self.card)

    def test_parse_effect(self) -> None:
        eff = parse_effect(self.card)
        self.assertEqual(eff.cost_if_legendary, 1)
        self.assertEqual(eff.damage, 4)

    def test_effective_cost(self) -> None:
        me = SideState(mana=5)
        foe = SideState()
        board = Board([me, foe])
        self.assertEqual(effective_cost(self.card, board, 0, self.db), 5)

        me.board.append(Unit(card_id="BE_287", name="传说随从", atk=8, hp=1))
        self.assertEqual(effective_cost(self.card, board, 0, self.db), 1)
        me.board.clear()

        me.weapon = Unit(card_id="LEGENDARY_WEAPON", name="传说武器", atk=3, hp=2)
        card = Card(id="LEGENDARY_WEAPON", name="传说武器", cost=3, type="WEAPON",
                    rarity="LEGENDARY")
        self.assertEqual(effective_cost(self.card, board, 0, CardDB([card])), 1)
        me.weapon = None

        me.has_legendary_quest = True
        self.assertEqual(effective_cost(self.card, board, 0, self.db), 1)
        me.has_legendary_quest = False

    def test_normal_spell_not_discounted(self) -> None:
        normal = Card(id="NORMAL", name="普通法术", cost=5, type="SPELL",
                      text="对所有随从造成4点伤害。")
        me = SideState()
        board = Board([me, SideState()])
        me.board.append(Unit(card_id="BE_287", name="传说随从", atk=8, hp=1))
        self.assertEqual(effective_cost(normal, board, 0, self.db), 5)


class DevourerVariantTest(unittest.TestCase):
    def test_variant_mapping(self) -> None:
        cases = {
            "BE_781T2": {"blood": 1},
            "BE_781T6": {"frost": 2},
            "BE_781T9": {"unholy": 2},
            "BE_781T11": {"blood": 1, "frost": 1},
            "BE_781T1": {"blood": 1, "frost": 1, "unholy": 1},
        }
        for expected, rune in cases.items():
            with self.subTest(rune=rune):
                self.assertEqual(devourer_variant_id(rune), expected)
        self.assertIsNone(devourer_variant_id({}))
        self.assertIsNone(devourer_variant_id({"blood": 0}))

    def test_parse_variant_effects(self) -> None:
        db = cards.load()
        t3 = parse_effect(db.get("BE_781T3"))
        self.assertEqual(t3.destroy_n, 2)
        t7 = parse_effect(db.get("BE_781T7"))
        self.assertEqual((t7.draw_n, t7.draw_discount), (3, 3))
        t16 = parse_effect(db.get("BE_781T16"))
        self.assertEqual((t16.destroy_n, t16.summon_n, t16.summon_cost), (1, 2, 6))

    def test_apply_action_transforms_by_last_rune(self) -> None:
        db = cards.load()
        card = db.get("BE_781")
        self.assertIsNotNone(card)
        me = SideState(mana=7, hand=[card], last_rune={"blood": 2})
        foe = SideState()
        foe.board.extend([
            Unit(card_id="a", name="甲", atk=1, hp=2),
            Unit(card_id="b", name="乙", atk=2, hp=3),
            Unit(card_id="c", name="丙", atk=3, hp=4),
        ])
        board = Board([me, foe])
        after = apply_action(board, 0, Action("play", card_idx=0), db)
        alive = [u.name for u in after.sides[1].board if u.alive]
        self.assertEqual(alive, ["丙"])

        me2 = SideState(mana=7, hand=[card])
        foe2 = SideState()
        foe2.board.extend([
            Unit(card_id="a", name="甲", atk=1, hp=2),
            Unit(card_id="b", name="乙", atk=2, hp=3),
        ])
        after2 = apply_action(Board([me2, foe2]), 0, Action("play", card_idx=0), db)
        self.assertEqual(len([u for u in after2.sides[1].board if u.alive]), 2)


class SourceShapeTest(unittest.TestCase):
    def test_all_changed_files_parse(self) -> None:
        for rel in ("hsai/cards.py", "hsai/state.py", "hsai/model_units.py",
                    "hsai/model_effects.py", "hsai/advisor.py", "hsai/policy_actions.py"):
            with self.subTest(file=rel):
                tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
                self.assertIsInstance(tree, ast.Module)
                self.assertTrue(tree.body, f"{rel} 解析出空模块（文件被截断？）")


if __name__ == "__main__":
    unittest.main()
