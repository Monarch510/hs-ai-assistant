"""Effect 三处一致性：字段 / parse_effect / apply_effect。

改卡牌效果时最怕「加了一个字段，解析或结算漏一处」—— 不会报错，
只会静默少结算。这里用表驱动把每条文本规则的解析与结算一起钉住。

不读 data/：卡牌对象直接构造，效果表在用例里换成空表，
只用内置文本规则，规则表的变化不会让这批用例忽绿忽红。
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai.cards import Card
from hsai import logutil, model, model_eval
from hsai.model import Board, Effect, SideState, Unit

def _card(text: str, **kw) -> Card:
    name = kw.pop("name", "测试牌")
    return Card(id="T_EFFECT", name=name, type=kw.pop("type", "SPELL"), text=text, **kw)

def _unit(name: str, atk: int = 2, hp: int = 5, **kw) -> Unit:
    return Unit(card_id="T_UNIT", name=name, atk=atk, hp=hp, **kw)

def _board(me: SideState | None = None, foe: SideState | None = None) -> tuple[Board, SideState, SideState]:
    a = me or SideState()
    b = foe or SideState()
    return Board([a, b], 5, 0, cards=None), a, b

# text -> {字段: 期望值}。每行都对应一类结算，见下面的独立用例。
PARSE_CASES = [
    ("造成3点伤害", {"damage": 3, "scope": "target"}),
    ("对所有敌方随从造成2点伤害", {"damage": 2, "scope": "enemy_minions"}),
    ("对所有随从造成2点伤害", {"damage": 2, "scope": "all_minions", "aoe": True}),
    ("对敌方英雄造成3点伤害", {"damage": 3, "scope": "enemy_hero"}),
    ("随机对一个敌人造成3点伤害", {"damage": 3, "scope": "random_enemy"}),
    ("消灭一个随从", {"destroy": True, "scope": "target"}),
    ("消灭所有攻击力小于3的随从", {"destroy": True, "scope": "all_minions", "min_atk": 3}),
    ("恢复5点生命值", {"heal": 5}),
    ("获得5点护甲", {"armor": 5}),
    ("冻结一个随从", {"freeze": True}),
    ("召唤两个1/1的僵尸", {"summon_atk": 1, "summon_hp": 1, "summon_count": 2}),
    ("使一个随从获得+2/+3", {"buff_atk": 2, "buff_hp": 3}),
    ("抽两张牌", {"draw": 2}),
    ("将所有随从的生命值变为1", {"set_hp": 1}),
]

class EffectConsistencyTest(unittest.TestCase):
    def setUp(self) -> None:
        # 效果表来自 data/effects.json；这里只用内置规则，避免测试依赖本机数据
        patcher = mock.patch.object(model, "_EFFECT_TABLE", {"keywords": {}, "patterns": []})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_parse_effect_table(self) -> None:
        """14 类效果的卡面文本都必须解出对应字段。"""
        for text, expected in PARSE_CASES:
            with self.subTest(text=text):
                eff = model.parse_effect(_card(text))
                for key, value in expected.items():
                    self.assertEqual(getattr(eff, key), value, f"{text} 的 {key}")
                self.assertTrue(eff.known, f"{text} 不该被判成未建模")

    def test_single_target_damage(self) -> None:
        eff = model.parse_effect(_card("造成3点伤害"))
        board, me, foe = _board()
        victim = _unit("敌方随从")
        mine = _unit("我方随从")
        foe.board.append(victim)
        me.board.append(mine)
        board.apply_effect(eff, me, victim)
        self.assertEqual(victim.hp, 2)
        self.assertEqual(mine.hp, 5)

    def test_single_target_damage_on_hero_includes_spell_damage(self) -> None:
        eff = model.parse_effect(_card("造成3点伤害"))
        board, me, foe = _board()
        me.board.append(_unit("法伤随从", spell_damage=2))
        hero = Unit(card_id="HERO", name="敌方英雄", atk=0, hp=30)
        foe.board.append(hero)
        board.apply_effect(eff, me, hero)
        self.assertEqual(foe.hero_hp, 25)

    def test_enemy_minions_damage(self) -> None:
        eff = model.parse_effect(_card("对所有敌方随从造成2点伤害"))
        board, me, foe = _board()
        a, b, mine = _unit("敌1"), _unit("敌2"), _unit("我方")
        foe.board.extend([a, b])
        me.board.append(mine)
        board.apply_effect(eff, me, None)
        self.assertEqual((a.hp, b.hp, mine.hp), (3, 3, 5))

    def test_all_minions_damage_is_aoe(self) -> None:
        eff = model.parse_effect(_card("对所有随从造成2点伤害"))
        self.assertTrue(eff.aoe)
        board, me, foe = _board()
        mine, theirs = _unit("我方"), _unit("敌方")
        me.board.append(mine)
        foe.board.append(theirs)
        board.apply_effect(eff, me, None)
        self.assertEqual((mine.hp, theirs.hp), (3, 3))

    def test_enemy_hero_scope_only_hits_hero(self) -> None:
        eff = model.parse_effect(_card("对敌方英雄造成3点伤害"))
        board, me, foe = _board()
        theirs = _unit("敌方随从")
        foe.board.append(theirs)
        board.apply_effect(eff, me, None)
        self.assertEqual(foe.hero_hp, 27)
        self.assertEqual(theirs.hp, 5)

    def test_random_enemy_hits_minion_then_face(self) -> None:
        eff = model.parse_effect(_card("随机对一个敌人造成3点伤害"))
        board, me, foe = _board()
        theirs = _unit("敌方随从")
        foe.board.append(theirs)
        board.apply_effect(eff, me, None)
        self.assertEqual(theirs.hp, 2)
        foe.board.clear()
        board.apply_effect(eff, me, None)
        self.assertEqual(foe.hero_hp, 27)

    def test_destroy_target(self) -> None:
        eff = model.parse_effect(_card("消灭一个随从"))
        board, me, foe = _board()
        victim = _unit("敌方随从")
        foe.board.append(victim)
        board.apply_effect(eff, me, victim)
        self.assertFalse(victim.alive)
        self.assertNotIn(victim, foe.board)

    def test_destroy_all_minions_kills_low_attack(self) -> None:
        """「小于3」杀低攻、留高攻——方向由卡面决定，不能写死成杀高攻。"""
        eff = model.parse_effect(_card("消灭所有攻击力小于3的随从"))
        self.assertEqual(eff.min_atk, 3)
        self.assertEqual(eff.min_atk_op, "<")
        board, me, foe = _board()
        low_mine, high_mine = _unit("我方1攻", 1), _unit("我方4攻", 4)
        low_foe, high_foe = _unit("敌方2攻", 2), _unit("敌方5攻", 5)
        me.board.extend([low_mine, high_mine])
        foe.board.extend([low_foe, high_foe])
        board.apply_effect(eff, me, None)
        self.assertEqual([u.alive for u in (low_mine, high_mine, low_foe, high_foe)],
                         [False, True, False, True])

    def test_heal_friendly_minion_and_hero_cap(self) -> None:
        eff = model.parse_effect(_card("恢复5点生命值"))
        board, me, foe = _board(me=SideState(hero_hp=28))
        wounded = _unit("受伤随从", hp=3)
        wounded.max_hp = 8
        me.board.append(wounded)
        board.apply_effect(eff, me, wounded)
        self.assertEqual(wounded.hp, 8)          # 不超过 max_hp
        hero = Unit(card_id="HERO", name="我方英雄", atk=0, hp=28)
        board.apply_effect(eff, me, hero)
        self.assertEqual(me.hero_hp, 30)         # 英雄回血封顶 30

    def test_armor_is_applied(self) -> None:
        """armor 只在亡语里结算过；普通法术/技能拿到护甲会被静默丢掉。"""
        eff = model.parse_effect(_card("获得5点护甲"))
        self.assertEqual(eff.armor, 5)
        board, me, foe = _board()
        board.apply_effect(eff, me, None)
        self.assertEqual(me.armor, 5)

    def test_freeze_target(self) -> None:
        eff = model.parse_effect(_card("冻结一个随从"))
        board, me, foe = _board()
        victim = _unit("敌方随从")
        foe.board.append(victim)
        board.apply_effect(eff, me, victim)
        self.assertTrue(victim.frozen)
        self.assertFalse(victim.can_attack_now)

    def test_summon_count_and_stats(self) -> None:
        eff = model.parse_effect(_card("召唤两个1/1的僵尸"))
        board, me, foe = _board()
        board.apply_effect(eff, me, None)
        self.assertEqual(len(me.board), 2)
        self.assertEqual([(u.atk, u.hp) for u in me.board], [(1, 1), (1, 1)])
        self.assertEqual(len(foe.board), 0)

    def test_buff_target(self) -> None:
        eff = model.parse_effect(_card("使一个随从获得+2/+3"))
        board, me, foe = _board()
        target = _unit("我方随从")
        me.board.append(target)
        board.apply_effect(eff, me, target)
        self.assertEqual((target.atk, target.hp, target.max_hp), (4, 8, 8))

    def test_draw_and_empty_deck_fatigue(self) -> None:
        eff = model.parse_effect(_card("抽两张牌"))
        board, me, foe = _board()
        me.deck = [_card("抽牌", name=f"第{i}张") for i in range(2)]
        board.apply_effect(eff, me, None)
        self.assertEqual((len(me.hand), len(me.deck)), (2, 0))
        board.apply_effect(eff, me, None)
        self.assertEqual(me.fatigue, 2)
        self.assertEqual(me.hero_hp, 27)         # 疲劳 1 + 2

    def test_set_hp_both_sides(self) -> None:
        eff = model.parse_effect(_card("将所有随从的生命值变为1"))
        board, me, foe = _board()
        mine, theirs = _unit("我方", hp=9), _unit("敌方", hp=7)
        me.board.append(mine)
        foe.board.append(theirs)
        board.apply_effect(eff, me, None)
        self.assertEqual((mine.hp, theirs.hp), (1, 1))

    def test_hand_buff_hp_only_applies(self) -> None:
        """「手牌中所有随从 +0/+2」：buff_atk 是 0 也得加血，不能被当成没效果。"""
        board, me, foe = _board()
        me.hand = [_card("", name="手牌随从", type="MINION", atk=2, health=3)]
        board.apply_effect(Effect(buff_hand=True, buff_atk=0, buff_hp=2), me, None)
        self.assertEqual((me.hand[0].atk, me.hand[0].health), (2, 5))

    def test_hand_buff_atk_only_unchanged(self) -> None:
        board, me, foe = _board()
        me.hand = [_card("", name="手牌随从", type="MINION", atk=2, health=3)]
        board.apply_effect(Effect(buff_hand=True, buff_atk=3, buff_hp=0), me, None)
        self.assertEqual((me.hand[0].atk, me.hand[0].health), (5, 3))

    def test_hand_buff_all_minions_not_just_first(self) -> None:
        """「使你手牌中的随从牌获得+N生命值」是整手牌：修复前只加第一张。"""
        eff = model.parse_effect(_card("战吼：使你手牌中的随从牌获得+1生命值。"))
        self.assertTrue(eff.buff_hand_all)
        board, me, foe = _board()
        me.hand = [_card("", name=f"随从{i}", type="MINION", atk=2, health=3) for i in range(3)]
        me.hand.append(_card("", name="法术", type="SPELL", atk=2, health=3))
        board.apply_effect(eff, me, None)
        self.assertEqual([(c.atk, c.health) for c in me.hand[:3]], [(2, 4), (2, 4), (2, 4)])
        self.assertEqual((me.hand[3].atk, me.hand[3].health), (2, 3))

    def test_hand_buff_double_only_touches_one_card(self) -> None:
        """漂浮教程那族是「一张随机随从牌」：不能因为上面那族改成全加就跟着全加。"""
        eff = model.parse_effect(_card(
            "使一个随从和你手牌中的一张随机随从牌获得等同于本牌法力值消耗双倍的属性值。",
            cost=2))
        self.assertTrue(eff.buff_hand)
        self.assertFalse(eff.buff_hand_all)
        board, me, foe = _board()
        me.hand = [_card("", name=f"随从{i}", type="MINION", atk=2, health=3) for i in range(3)]
        board.apply_effect(eff, me, None)
        changed = [i for i, c in enumerate(me.hand) if (c.atk, c.health) != (2, 3)]
        self.assertEqual(changed, [0])

    def test_hand_buff_junk_entry_is_skipped_but_logged(self) -> None:
        """手牌里混进非 Card 的东西：跳过它，但不能静默 —— 少算一次加成要留一行记录。"""
        board, me, foe = _board()
        me.hand = [_JunkMinion(),
                   _card("", name="手牌随从", type="MINION", atk=2, health=3)]
        log = Path(tempfile.mkdtemp()) / "hsai.log"
        with mock.patch.object(logutil, "LOG_FILE", log):
            board.apply_effect(
                Effect(buff_hand=True, buff_hand_all=True, buff_atk=3, buff_hp=0), me, None)
        self.assertEqual((me.hand[0].atk, me.hand[0].health), (2, 3), "跳过的那张不能被动")
        self.assertEqual((me.hand[1].atk, me.hand[1].health), (5, 3))
        self.assertIn("加成失败", log.read_text(encoding="utf-8"))

    def test_hand_buff_unexpected_error_is_not_swallowed(self) -> None:
        """收窄的意义：不是 replace 会抛的那两种异常要冒出来，不能静默少算一次加成。"""
        board, me, foe = _board()
        me.hand = [_ExplodingMinion()]
        with self.assertRaises(KeyError):
            board.apply_effect(Effect(buff_hand=True, buff_atk=3, buff_hp=0), me, None)

    def test_unknown_effect_does_not_crash(self) -> None:
        """认不出的牌会被建议引擎降权，结算时不能崩。"""
        board, me, foe = _board()
        board.apply_effect(Effect(known=False), me, None)
        self.assertEqual((me.hero_hp, me.armor, len(me.board), len(me.hand)), (30, 0, 0, 0))

    def test_lethal_bonus_weight_is_ignored(self) -> None:
        """DEFAULT_WEIGHTS 里没有 lethal_bonus，读它只会让分数随外部权重漂移。"""
        board, me, foe = _board(me=SideState(hero_hp=10))
        foe.board.append(_unit("打手", atk=12))
        self.assertGreaterEqual(foe.board_attack, me.hero_hp + me.armor)
        self.assertEqual(model.evaluate(board, {"lethal_bonus": 0}, perspective=0),
                         model.evaluate(board, {"lethal_bonus": 100}, perspective=0))

    def test_defensive_step_remains_and_quiet_board_is_unchanged(self) -> None:
        quiet, me, foe = _board()
        self.assertLess(foe.board_attack, me.hero_hp + me.armor)
        self.assertEqual(model.evaluate(quiet, {"lethal_bonus": 0}),
                         model.evaluate(quiet, {"lethal_bonus": 100}))
        self.assertEqual(model.evaluate(quiet), model.evaluate(quiet, {"lethal_bonus": 100}))
        # 防守阶跃还在：把对手攻击力抬到斩杀线，分数要掉一大截
        hit, me2, foe2 = _board(me=SideState(hero_hp=10))
        foe2.board.append(_unit("打手", atk=10))
        safe, _, foe3 = _board(me=SideState(hero_hp=10))
        foe3.board.append(_unit("打手", atk=9))
        self.assertLess(model.evaluate(hit) - model.evaluate(safe), -400)

    def test_defensive_step_ignores_unattackable_minions(self) -> None:
        """对面斩杀线要按「这回合真能打过来多少」算。

        冻结/休眠/突袭刚入场的随从场攻打不出来，用不过滤的 board_attack 会提前触发 -420。
        """
        for flag in ("frozen", "dormant", "rush_only", "cannot_attack_hero"):
            with self.subTest(flag=flag):
                hit, me, foe = _board(me=SideState(hero_hp=10))
                foe.board.append(_unit("打手", atk=12, **{flag: True}))
                self.assertGreaterEqual(foe.board_attack, me.hero_hp + me.armor)  # 场攻口径仍算它
                safe, _, foe2 = _board(me=SideState(hero_hp=10))
                foe2.board.append(_unit("打手", atk=9, **{flag: True}))
                self.assertGreater(model.evaluate(hit) - model.evaluate(safe), -400)

    def test_attackable_attack_matches_legal_actions_face_routes(self) -> None:
        """斩杀线的口径 = legal_actions 里所有能打脸的攻击伤害之和。

        以前只对着 live 的过滤条件修一半（漏了 cannot_attack_hero），这里直接
        把两个口径钉在一起：以后任何一边改了过滤条件，这个用例都会红。
        """
        from hsai import policy

        cases: list[tuple[str, list[Unit]]] = [
            ("普通随从", [_unit("打手", atk=12)]),
            ("冻结", [_unit("打手", atk=12, frozen=True)]),
            ("休眠", [_unit("打手", atk=12, dormant=True)]),
            ("突袭刚入场", [_unit("打手", atk=12, rush_only=True)]),
            ("不能攻击英雄", [_unit("打手", atk=12, cannot_attack_hero=True)]),
            ("嘲讽在场", [_unit("墙", atk=1, taunt=True), _unit("打手", atk=12)]),
            ("多只混合", [_unit("打手", atk=7), _unit("冻住", atk=9, frozen=True),
                          _unit("面壁", atk=9, cannot_attack_hero=True)]),
        ]
        for label, units in cases:
            with self.subTest(case=label):
                board, _, foe = _board()
                foe.board.extend(units)
                # 对局里打脸只有两条路：随从 attack 和英雄 hero_attack（后者这里没刀没次数）
                face = 0
                for a in policy.legal_actions(board, 1, None):
                    if a.target != "enemy_hero":
                        continue
                    if a.kind == "attack":
                        face += foe.board[a.unit_idx].atk
                    elif a.kind == "hero_attack":
                        face += max(foe.hero_atk, foe.weapon.atk if foe.weapon else 0)
                self.assertEqual(model_eval._attackable_attack(foe), face)

    def test_defensive_step_ignores_broken_weapon(self) -> None:
        """耐久 0 的刀不能再算一次「打脸攻击力」。"""
        hit, me, foe = _board(me=SideState(hero_hp=4))
        foe.weapon = _unit("断刀", atk=5, hp=0)
        self.assertGreaterEqual(foe.weapon.atk, me.hero_hp + me.armor)
        safe, _, foe2 = _board(me=SideState(hero_hp=4))
        foe2.weapon = _unit("断刀", atk=3, hp=0)
        self.assertGreater(model.evaluate(hit) - model.evaluate(safe), -400)

    def test_default_weights_are_unchanged(self) -> None:
        self.assertEqual(sorted(model.DEFAULT_WEIGHTS),
                         ["aoe_risk", "face", "fatigue", "hand", "health", "taunt", "tempo"])
        self.assertEqual(len(model.DEFAULT_WEIGHTS), 7)


class _JunkMinion:
    """看着像随从牌、但不是 dataclass —— 手牌里混进来的脏数据。"""

    type = "MINION"
    atk = 2
    health = 3


class _ExplodingMinion:
    """读属性就炸的东西：这不是「加成算不了」，是真 bug，不能被静默吞掉。"""

    type = "MINION"

    @property
    def atk(self):
        raise KeyError("崩了")


if __name__ == "__main__":
    unittest.main()
