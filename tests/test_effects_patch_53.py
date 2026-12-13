"""待补牌第三批（8-11）：瓶装影叶 / 统一着装 / 电流导联 / 毁伤获罪。"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.cards import Card
from hsai.model import Board, SideState, Unit, parse_effect
from hsai.model_units import summon_random_minion
from hsai.policy_actions import Action, apply_action

DB = cards.load()


class Patch53Test(unittest.TestCase):
    def test_08_shadowleaf_bottle_parse(self) -> None:
        eff = parse_effect(DB.get("WW_393"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.damage, 10)
        self.assertTrue(eff.minion_only)

        bottle = parse_effect(DB.get("WW_393t"))
        self.assertTrue(bottle.known)
        self.assertEqual(bottle.damage, 10)

    def test_08_shadowleaf_bottle_settlement(self) -> None:
        # 影叶入侵打出 10 伤打到 3 血随从，溢出 7 存瓶；瓶装影叶打出应打 7
        me = SideState(hero_hp=30, mana=10, hand=[DB.get("WW_393t")],
                       shadowleaf_bottle=7)
        foe = SideState(hero_hp=30, board=[Unit("", "靶子", 1, 30)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        target = nb.sides[1].board[0]
        self.assertEqual(target.hp, 23)
        self.assertEqual(nb.sides[0].shadowleaf_bottle, 0)

    def test_08_shadowleaf_bottle_reverse_fallback(self) -> None:
        # 没有存瓶时按原术 10 点兜底，不能是 0
        eff = parse_effect(DB.get("WW_393t"))
        self.assertEqual(eff.damage, 10)
        me = SideState(hero_hp=30, mana=10, hand=[DB.get("WW_393t")])
        foe = SideState(hero_hp=30, board=[Unit("", "靶子", 1, 30)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        self.assertEqual(nb.sides[1].board[0].hp, 20)

    def test_09_uniform_parse(self) -> None:
        eff = parse_effect(DB.get("VAC_324"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.transform_bump, 1)
        self.assertEqual(eff.scope, "target")

    def test_09_uniform_settlement(self) -> None:
        # 统一着装：目标变形成费用+1 的随从，并在己方召唤一个复制
        me = SideState(hero_hp=30, mana=10, hand=[DB.get("VAC_324")])
        foe = SideState(hero_hp=30, board=[Unit("EX1_010", "狼人渗透者", 1, 3)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        transformed = nb.sides[1].board[0]
        # 目标是 1 费随从，变形后应变成 2 费随从；复制体与它同卡
        self.assertEqual(DB.get(transformed.card_id).cost, 2)
        self.assertEqual(len(nb.sides[0].board), 1)
        self.assertEqual(nb.sides[0].board[0].card_id, transformed.card_id)

    def test_09_uniform_reverse(self) -> None:
        eff = parse_effect(Card("T_U", "假着装", 3, "SHAMAN", "SPELL",
                                text="使一个随从获得+1/+1。"))
        self.assertEqual(eff.transform_bump, 0)
        self.assertFalse(eff.arms_adjacent)

    def test_10_current_conduit_parse(self) -> None:
        eff = parse_effect(DB.get("YOG_522"))
        self.assertTrue(eff.known)
        self.assertTrue(eff.arms_adjacent)
        self.assertEqual(eff.scope, "none")

    def test_10_current_conduit_settlement(self) -> None:
        # 电流导联：下一个指向随从的法术，同时打到目标左右邻居
        conduit = DB.get("YOG_522")
        bolt = DB.get("CS2_029") or DB.get("EX1_241")
        if bolt is None:
            bolt = Card("T_BOLT", "火球", 4, "MAGE", "SPELL",
                        text="造成6点伤害。")
        me = SideState(hero_hp=30, mana=10, hand=[conduit, bolt])
        foe = SideState(hero_hp=30, board=[
            Unit("", "左", 1, 10), Unit("", "中", 1, 10), Unit("", "右", 1, 10)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0), DB)
        self.assertTrue(nb.sides[0].next_spell_adjacent)
        nb = apply_action(nb, 0, Action("play", card_idx=0, target="enemy:1"), DB)
        self.assertFalse(nb.sides[0].next_spell_adjacent)

    def test_10_current_conduit_reverse(self) -> None:
        eff = parse_effect(Card("T_NO_ADJ", "直伤", 2, "MAGE", "SPELL",
                                text="造成3点伤害。"))
        self.assertFalse(eff.arms_adjacent)

    def test_11_snake_oil_reword(self) -> None:
        # 毁伤获罪只换注记，不改解析（仍是有牌可认、但未建模）
        eff = parse_effect(DB.get("CAP_405t1"))
        self.assertTrue(eff.known)
        self.assertEqual(eff.damage, 0)
        self.assertEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
