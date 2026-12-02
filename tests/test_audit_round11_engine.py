"""引擎审计修复 M6/S1/S9：先写复现用例，再改代码。"""

from __future__ import annotations

import unittest

from hsai import policy
from hsai.cards import Card, CardDB
from hsai.model import Board, SideState, Unit
from hsai.policy_actions import Action


def _board(me: SideState, foe: SideState) -> Board:
    return Board([me, foe], 5, 0, cards=CardDB([]))


class WeaponAttackParityTest(unittest.TestCase):
    """M6：斩杀估算与 legal_actions / apply_action 对武器耐久必须同口径。"""

    def test_windfury_weapon_durability_caps_swings_in_lethal(self) -> None:
        # hero_atk 已含武器攻击力（advisor 直接读 ATK 标签），5/1 风怒刀只够挥一次
        me = SideState(hero_hp=30, hero_atk=5, hero_attacks_left=2,
                       weapon=Unit("", "风怒刀", 5, 1))
        r = policy.max_face_damage(_board(me, SideState(hero_hp=8)), 0, CardDB([]))
        self.assertEqual(r["attack"], 5)
        self.assertFalse(r["lethal"])

    def test_broken_weapon_has_no_hero_attack_action(self) -> None:
        me = SideState(hero_hp=30, hero_atk=0, hero_attacks_left=0,
                       weapon_attacks_left=1, weapon=Unit("", "碎刀", 5, 0))
        acts = policy.legal_actions(_board(me, SideState(hero_hp=30)), 0, CardDB([]))
        self.assertEqual([a for a in acts if a.kind == "hero_attack"], [])

    def test_legal_hero_attack_implies_face_damage(self) -> None:
        me = SideState(hero_hp=30, hero_attacks_left=1,
                       weapon=Unit("", "刀", 3, 2))
        board = _board(me, SideState(hero_hp=30))
        acts = policy.legal_actions(board, 0, CardDB([]))
        self.assertTrue(any(a.kind == "hero_attack" and a.target == "enemy_hero" for a in acts))
        self.assertGreater(policy.max_face_damage(board, 0, CardDB([]))["attack"], 0)


class LifestealHealTest(unittest.TestCase):
    """S1：吸血按实际扣血量回血，圣盾挡下就一点都不回。"""

    def _heal_after_attack(self, target_hp: int, divine: bool) -> int:
        me = SideState(hero_hp=10)
        me.board.append(Unit("", "吸血", 3, 3, lifesteal=True, attacks_left=1))
        foe = SideState(hero_hp=30)
        foe.board.append(Unit("", "目标", 1, target_hp, divine=divine))
        board = _board(me, foe)
        nb = policy.apply_action(board, 0, Action("attack", unit_idx=0, target="enemy:0"), CardDB([]))
        return nb.sides[0].hero_hp

    def test_divine_shield_heals_zero(self) -> None:
        self.assertEqual(self._heal_after_attack(1, True), 10)

    def test_heals_actual_damage_not_max_hp_plus_nine(self) -> None:
        self.assertEqual(self._heal_after_attack(2, False), 12)
        self.assertEqual(self._heal_after_attack(5, False), 13)


class ManaFloorTest(unittest.TestCase):
    """S9：法力不够时直接构造的 play 动作不能白打一张牌。"""

    def test_cannot_play_card_without_mana(self) -> None:
        me = SideState(hero_hp=30, mana=1, max_mana=1,
                       hand=[Card(id="EXP", name="昂贵法术", cost=4, type="SPELL", text="")])
        foe = SideState(hero_hp=20)
        nb = policy.apply_action(_board(me, foe), 0,
                                 Action("play", card_idx=0, target="enemy_hero"), CardDB([]))
        self.assertEqual(nb.sides[0].mana, 1)
        self.assertEqual(len(nb.sides[0].hand), 1)
        self.assertEqual(nb.sides[1].hero_hp, 20)


if __name__ == "__main__":
    unittest.main()
