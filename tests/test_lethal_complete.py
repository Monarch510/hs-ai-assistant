"""斩杀估算要和 apply_action 同一口径：场上法伤、英雄攻击、武器次数。

这些用例对应 00-现状 §2.3 / §3.5 的缺口：漏算任何一项都会「理论能斩却判不能」。
"""

from __future__ import annotations

import unittest

from hsai import cards, policy
from hsai.model import Board, SideState, Unit
from hsai.policy_actions import effective_cost

DB = cards.load()


def _board(opp_hp: int = 30, mana: int = 10,
           hero_atk: int = 0, hero_attacks_left: int = 0) -> Board:
    return Board([SideState(hero_hp=30, mana=mana, max_mana=mana,
                            hero_atk=hero_atk, hero_attacks_left=hero_attacks_left),
                  SideState(hero_hp=opp_hp)], 9, 0, cards=DB)


class SpellDamageTest(unittest.TestCase):
    def test_field_spell_damage_adds_to_face_spell(self) -> None:
        b = _board()
        b.sides[0].board.append(Unit("", "法伤随从", 0, 2, spell_damage=1))
        b.sides[0].board.append(Unit("", "法伤随从", 0, 2, spell_damage=1))
        b.sides[0].hand = [DB.by_name_or_id("火球术")]
        r = policy.max_face_damage(b, 0, DB)
        self.assertEqual(r["spell"], 8)          # 6 + 1 + 1，修复前是 6

    def test_spell_matches_apply_action(self) -> None:
        """同一个数不能有两套算法：斩杀里的 spell 要等于模拟结算掉的血。"""
        b = _board()
        b.sides[0].board.append(Unit("", "法伤随从", 0, 2, spell_damage=1))
        b.sides[0].hand = [DB.by_name_or_id("火球术")]
        r = policy.max_face_damage(b, 0, DB)
        act = next(a for a in policy.legal_actions(b, 0, DB)
                   if a.kind == "play" and "火球术" in a.desc and "打脸" in a.desc)
        after = policy.apply_action(b, 0, act, DB)
        self.assertEqual(30 - after.sides[1].hero_hp, r["spell"])


class HeroAttackTest(unittest.TestCase):
    def test_hero_attack_counts_toward_lethal(self) -> None:
        b = _board(opp_hp=3, hero_atk=3, hero_attacks_left=1)
        r = policy.max_face_damage(b, 0, DB)
        self.assertEqual(r["attack"], 3)         # 修复前英雄攻击完全不算
        self.assertTrue(r["lethal"])

    def test_windfury_hero_swings_twice_without_double_counting_weapon(self) -> None:
        b = _board(hero_atk=2, hero_attacks_left=2)
        b.sides[0].weapon = Unit("", "风怒武器", 2, 2, windfury=True)
        r = policy.max_face_damage(b, 0, DB)
        self.assertEqual(r["attack"], 4)         # 2 攻 × 2 次，不是 2 + 2 + 2

    def test_broken_weapon_still_allows_one_more_swing(self) -> None:
        """刀碎了还有英雄自己的攻击力：耐久只该夹武器那几次，不该把挥击次数一起夹死。"""
        b = _board(opp_hp=30, hero_atk=6, hero_attacks_left=2)
        b.sides[0].weapon = Unit("", "风怒刀", 3, 1, windfury=True)
        r = policy.max_face_damage(b, 0, DB)
        self.assertEqual(r["attack"], 9)         # 6（带刀）+ 3（碎刀后剩英雄自己的 3）

    def test_broken_weapon_swings_match_apply_action(self) -> None:
        """同一场景真打两次，掉的血要和斩杀估算的 attack 相等。"""
        b = _board(opp_hp=30, hero_atk=6, hero_attacks_left=2)
        b.sides[0].weapon = Unit("", "风怒刀", 3, 1, windfury=True)
        r = policy.max_face_damage(b, 0, DB)
        after = b
        for _ in range(2):
            act = next(a for a in policy.legal_actions(after, 0, DB) if a.kind == "hero_attack")
            after = policy.apply_action(after, 0, act, DB)
        self.assertEqual(30 - after.sides[1].hero_hp, r["attack"])

    def test_hero_that_already_attacked_adds_nothing(self) -> None:
        b = _board(hero_atk=3, hero_attacks_left=0)
        b.sides[0].weapon = Unit("", "武器", 2, 2)
        r = policy.max_face_damage(b, 0, DB)
        self.assertEqual(r["attack"], 0)         # 0 次是「打过了」，不是「未知」
        self.assertFalse(r["lethal"])


class LegendaryDiscountLethalTest(unittest.TestCase):
    """条件减费的直伤牌：斩杀估算要和 legal_actions / apply_action 同一个口径。"""

    def setUp(self) -> None:
        self.spell = cards.Card(id="T_DISCOUNT", name="传说直伤", cost=5, type="SPELL",
                                text="造成4点伤害。如果你控制着传说牌，本牌的法力值消耗为（1）点。")
        legend = cards.Card(id="T_LEGEND", name="传说随从", cost=8, type="MINION",
                            rarity="LEGENDARY", atk=0, health=5)
        self.db = cards.CardDB([self.spell, legend])

    def _board(self, with_legend: bool) -> Board:
        me = SideState(mana=1, max_mana=1, hand=[self.spell])
        if with_legend:
            me.board.append(Unit("T_LEGEND", "传说随从", 0, 5))
        else:
            me.board.append(Unit("", "普通随从", 0, 5))
        return Board([me, SideState(hero_hp=30)], 9, 0, cards=self.db)

    def test_discount_changes_cost_and_playability(self) -> None:
        """同一条牌：有传说牌 1 费可打，没有则 5 费打不出。"""
        with_legend, without = self._board(True), self._board(False)
        self.assertEqual(effective_cost(self.spell, with_legend, 0, self.db), 1)
        self.assertEqual(effective_cost(self.spell, without, 0, self.db), 5)
        self.assertTrue([a for a in policy.legal_actions(with_legend, 0, self.db)
                         if a.kind == "play"])
        self.assertFalse([a for a in policy.legal_actions(without, 0, self.db)
                          if a.kind == "play"])

    def test_discounted_spell_counts_toward_lethal(self) -> None:
        # 有传说牌：减到 1 费打得出去 → 4 点直伤要进斩杀（修前按裸 5 费算，spell 是 0）
        self.assertEqual(policy.max_face_damage(self._board(True), 0, self.db)["spell"], 4)
        # 对照：没传说牌，同一张牌仍要 5 费，1 费回合打不出 → 不算斩杀
        self.assertEqual(policy.max_face_damage(self._board(False), 0, self.db)["spell"], 0)


if __name__ == "__main__":
    unittest.main()
