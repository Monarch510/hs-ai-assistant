"""把复盘结论落进规则引擎的两条：

1. 脏鼠（CFM_790）战吼白送对手一个随从，只有我方有场面或手里有能打出的单解
   时才出，否则 policy_plan 给它扣分；
2. 克苏恩四技能集齐后帝国之眼四倍，只差最后一个（或帝国之眼已在手）时，
   优先补上还没触发的那个，而不是按单次收益排。
"""

import unittest

from hsai import model, policy
from hsai.cards import Card
from hsai.model_effects import parse_effect
from hsai.policy_actions import Action
from hsai.policy_plan import _gift_penalty


def _board(mana: int = 2, hero_hp: int = 30):
    me = model.SideState(hero_hp=hero_hp, mana=mana)
    foe = model.SideState(hero_hp=30)
    return model.Board([me, foe], mana, 0), me


def _card(cid: str, name: str, cost: int = 0, type_: str = "SPELL", text: str = ""):
    return Card(id=cid, name=name, cost=cost, type=type_, text=text)


class DirtyRatRuleTest(unittest.TestCase):
    def test_battlecry_is_modelled(self):
        card = _card("CFM_790", "卑劣的脏鼠", 2, "MINION",
                     "嘲讽。战吼：使你的对手随机从手牌中召唤一个随从。")
        self.assertTrue(parse_effect(card).summon_opp)

    def test_penalty_without_board_or_removal(self):
        b, me = _board(mana=2)
        me.hand.append(_card("CFM_790", "卑劣的脏鼠", 2, "MINION",
                             "嘲讽。战吼：使你的对手随机从手牌中召唤一个随从。"))
        act = Action("play", card_idx=0)
        self.assertLess(_gift_penalty(act, 0, b, None), 0)

    def test_no_penalty_with_own_board(self):
        b, me = _board(mana=2)
        me.board.append(model.Unit(card_id="", name="随从", atk=2, hp=2))
        me.hand.append(_card("CFM_790", "卑劣的脏鼠", 2, "MINION",
                             "嘲讽。战吼：使你的对手随机从手牌中召唤一个随从。"))
        act = Action("play", card_idx=0)
        self.assertEqual(_gift_penalty(act, 0, b, None), 0.0)

    def test_no_penalty_with_castable_removal(self):
        b, me = _board(mana=2)
        me.hand.append(_card("CFM_790", "卑劣的脏鼠", 2, "MINION",
                             "嘲讽。战吼：使你的对手随机从手牌中召唤一个随从。"))
        me.hand.append(_card("T_SMITE", "神圣惩击", 1, "SPELL", "对一个随从造成2点伤害。"))
        act = Action("play", card_idx=0)
        self.assertEqual(_gift_penalty(act, 0, b, None), 0.0)


def _options(*names):
    return [{"name": n} for n in names]


class CthunCompletionTest(unittest.TestCase):
    def test_last_missing_skill_beats_tier(self):
        b, me = _board()
        # 对面 3 个随从 → 愤怒是 tier 1；但只差「仆从」就集齐四技能
        foe = b.sides[1]
        for i in range(3):
            foe.board.append(model.Unit(card_id="", name=f"M{i}", atk=1, hp=1))
        me.cthun_used = {"克苏恩的愤怒", "克苏恩的领域", "克苏恩的凝视"}
        idx, why = policy._cthun_choice(b, 0, _options("克苏恩的愤怒", "克苏恩的仆从"), None)
        self.assertEqual(idx, 1)
        self.assertIn("集齐四技能", why)

    def test_imperial_in_hand_prefers_completion(self):
        b, me = _board()
        foe = b.sides[1]
        for i in range(3):
            foe.board.append(model.Unit(card_id="", name=f"M{i}", atk=1, hp=1))
        me.hand.append(_card("BE_013", "克苏恩，帝国之眼", 10, "MINION"))
        me.cthun_used = {"克苏恩的愤怒", "克苏恩的领域"}
        idx, _ = policy._cthun_choice(b, 0, _options("克苏恩的愤怒", "克苏恩的仆从"), None)
        self.assertEqual(idx, 1)

    def test_no_forced_completion_early(self):
        b, me = _board()
        foe = b.sides[1]
        for i in range(3):
            foe.board.append(model.Unit(card_id="", name=f"M{i}", atk=1, hp=1))
        me.cthun_used = {"克苏恩的凝视"}
        idx, _ = policy._cthun_choice(b, 0, _options("克苏恩的愤怒", "克苏恩的仆从"), None)
        self.assertEqual(idx, 0)


if __name__ == "__main__":
    unittest.main()
