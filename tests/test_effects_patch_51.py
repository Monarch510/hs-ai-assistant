"""待补牌第一批（1-5）：圣盾/法伤加成/手提箱/残骸/复制数。"""

from __future__ import annotations

import unittest

from hsai import cards, powerlog
from hsai.cards import Card
from hsai.model import Board, SideState, Unit, parse_effect
from hsai.model_effects import parse_effect as parse_eff
from hsai.policy_actions import Action, apply_action
from hsai.state import GameState

DB = cards.load()


def tag_change(tag: str, entity: int, value: int) -> "powerlog.Event":
    return powerlog.Event("tag_change", {"tag": tag, "entity": entity, "value": value}, "")


class Patch51Test(unittest.TestCase):
    def test_01_holy_libation(self) -> None:
        eff = parse_eff(DB.get("VAC_916"))
        self.assertTrue(eff.divine_shield)
        self.assertEqual(eff.scope, "target")

        card = DB.get("VAC_916")
        me = SideState(hero_hp=30, mana=10, hand=[card])
        foe = SideState(hero_hp=30)
        b = Board([me, foe], 5, 0, cards=DB)
        # 目标英雄不是 Unit：_find_unit 返回 None，直接走 apply_effect 的 hero 分支
        b2 = Board([me, foe], 5, 0, cards=DB)
        b2.apply_effect(eff, b2.sides[0], type("U", (), {"card_id": "HERO"})(), card)
        self.assertTrue(b2.sides[0].hero_divine)
        b2.damage_hero(b2.sides[0], 5)
        self.assertEqual(b2.sides[0].hero_hp, 30)
        self.assertFalse(b2.sides[0].hero_divine)
        b2.damage_hero(b2.sides[0], 5)
        self.assertEqual(b2.sides[0].hero_hp, 25)

    def test_01_reverse_no_shield_without_text(self) -> None:
        eff = parse_eff(Card("T_NO_SHIELD", "无盾", 1, "PRIEST", "SPELL",
                             text="对一个随从造成3点伤害。"))
        self.assertFalse(eff.divine_shield)

    def test_02_snake_oil(self) -> None:
        eff = parse_eff(DB.get("WW_331t"))
        self.assertTrue(eff.bonus_only)
        self.assertEqual(eff.damage, 0)

        me = SideState(hero_hp=30, mana=10, hand=[DB.get("WW_331t")])
        foe = SideState(hero_hp=30, board=[Unit("", "靶子", 1, 5)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        self.assertEqual(nb.sides[1].board[0].hp, 5)
        me2 = SideState(hero_hp=30, mana=10, hand=[DB.get("WW_331t")],
                        board=[Unit("", "法伤", 0, 1, spell_damage=1)])
        foe2 = SideState(hero_hp=30, board=[Unit("", "靶子", 1, 5)])
        b2 = Board([me2, foe2], 5, 0, cards=DB)
        nb2 = apply_action(b2, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        self.assertEqual(nb2.sides[1].board[0].hp, 4)

    def test_02_reverse_damage_card_not_bonus_only(self) -> None:
        eff = parse_eff(DB.get("CS2_029"))
        self.assertFalse(eff.bonus_only)
        self.assertEqual(eff.damage, 6)

    def test_03_suitcase(self) -> None:
        eff = parse_eff(DB.get("VAC_935t"))
        self.assertEqual(eff.draw, 2)
        me = SideState(hero_hp=30, mana=10, hand=[DB.get("VAC_935t")],
                       deck=[DB.get("CS2_029"), DB.get("CS2_029")])
        b = Board([me, SideState(hero_hp=30)], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0), DB)
        self.assertEqual(len([h for h in nb.sides[0].hand if h is not None]), 2)

    def test_03_reverse_plain_get_not_suitcase(self) -> None:
        eff = parse_eff(Card("T_GET", "普通获取", 1, "PRIEST", "SPELL",
                             text="获取一张法术牌。"))
        self.assertEqual(eff.draw, 0)
        self.assertFalse(eff.known)

    def test_04_wreckage(self) -> None:
        c = DB.get("WW_354")
        c2 = Card(c.id, c.name, c.cost, c.card_class, c.type, text=c.text, corpses=7)
        eff2 = parse_eff(c2)
        self.assertEqual(eff2.damage, 7)
        self.assertTrue(eff2.minion_only)

        st = GameState(DB)
        st.our_id = 1
        st.player_ids[1] = 100
        st._on_tag_change(type("E", (), {"data": {
            "tag": "CORPSES", "value": 9, "entity": 100, "ref": {}}})())
        self.assertEqual(st.corpses, 9)

        me = SideState(hero_hp=30, mana=10, hand=[c2])
        foe = SideState(hero_hp=30, board=[Unit("", "靶子", 1, 9)])
        b = Board([me, foe], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0, target="enemy:0"), DB)
        self.assertEqual(nb.sides[1].board[0].hp, 2)

    def test_04_reverse_not_minion_only(self) -> None:
        eff = parse_eff(Card("T_FACE", "打脸", 1, "PRIEST", "SPELL",
                             text="对一个敌人造成等同于你的残骸数量的伤害。"))
        self.assertFalse(eff.minion_only)

    def test_05_joyride(self) -> None:
        c = DB.get("WW_053")
        eff = parse_eff(c)
        self.assertEqual(eff.draw, 1)
        c2 = Card(c.id, c.name, c.cost, c.card_class, c.type, text=c.text,
                  opp_plays_last_turn=3)
        eff2 = parse_eff(c2)
        self.assertEqual(eff2.draw, 3)
        me = SideState(hero_hp=30, mana=10, hand=[c2], deck=[
            DB.get("CS2_029"), DB.get("CS2_029"), DB.get("CS2_029")])
        b = Board([me, SideState(hero_hp=30)], 5, 0, cards=DB)
        nb = apply_action(b, 0, Action("play", card_idx=0), DB)
        self.assertEqual(len([h for h in nb.sides[0].hand if h is not None]), 3)

    def test_05_reverse_not_copy_rule(self) -> None:
        eff = parse_eff(Card("T_COPY", "普通复制", 1, "PRIEST", "SPELL",
                             text="获取你对手手牌的一张复制。"))
        self.assertEqual(eff.draw, 0)


if __name__ == "__main__":
    unittest.main()
