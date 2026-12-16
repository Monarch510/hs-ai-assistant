"""局面数据结构：单位、一方状态、两方棋盘。

依赖 .model_effects（Effect / parse_effect）和 .cards；顶层不 import 门面 model（会成环）。
评估用的 _DB 缓存留在门面 model 上，这里需要时在函数内部回查。
"""

from __future__ import annotations

import copy
import dataclasses
import itertools
import random
from dataclasses import dataclass, field

from . import logutil
from .cards import Card
from .model_effects import Effect, atk_matches, parse_effect, unit_spell_damage, zhaoshi_cost

_UID = itertools.count(1)

@dataclass
class Unit:
    card_id: str
    name: str
    atk: int
    hp: int
    max_hp: int = 0
    taunt: bool = False
    divine: bool = False
    charge: bool = False
    rush: bool = False
    rush_only: bool = False       # 本回合只能攻击随从（突袭刚入场）
    reborn: bool = False          # 已经复生过（避免无限复活）
    dormant: bool = False         # 休眠：不能攻击，也不能被攻击
    windfury: bool = False
    lifesteal: bool = False
    poisonous: bool = False
    spell_damage: int = 0
    attacks_left: int = 1
    frozen: bool = False
    can_attack_now: bool = True
    alive: bool = True
    uid: int = field(default_factory=_UID.__next__)  # clone 后 x is u 失效，靠 uid 认同一只
    mega_windfury: bool = False
    cannot_attack_hero: bool = False

    def __post_init__(self) -> None:
        if self.max_hp <= 0:
            self.max_hp = max(self.hp, 1)

    @property
    def max_attacks(self) -> int:
        return 4 if self.mega_windfury else (2 if self.windfury else 1)

    @property
    def value(self) -> float:
        if not self.alive:
            return 0.0
        v = self.atk * 1.0 + self.hp * 1.05
        if self.taunt:
            v += 0.6
        if self.divine:
            v += 1.4 + self.atk * 0.2
        if self.max_attacks > 1:
            v += self.atk * (self.max_attacks - 1) * 0.5
        if self.poisonous:
            v += 1.5
        if self.lifesteal:
            v += 0.6
        if self.spell_damage:
            v += self.spell_damage * 1.2
        return v

    def take_damage(self, amount: int) -> int:
        """返回实际造成的伤害（圣盾会吃掉一次）。"""
        if amount <= 0 or not self.alive:
            return 0
        if self.divine:
            self.divine = False
            return 0
        self.hp -= amount
        if self.hp <= 0:
            self.alive = False
        return amount

    def heal(self, amount: int) -> None:
        if self.alive:
            self.hp = min(self.max_hp, self.hp + amount)

    def clone(self) -> "Unit":
        return copy.copy(self)


def summon_random_minion(cost: int, cards_ref, rng=None) -> "Unit | None":
    """从真实卡池按费用随机召唤随从；池子空时返回 None 让调用方回落占位。"""
    if cards_ref is None or not hasattr(cards_ref, "by_id"):
        return None
    if hasattr(cards_ref, "standard_pool_by_cost"):
        pool = cards_ref.standard_pool_by_cost(cost)
    else:
        # 外来的简化卡库没有标准赛制方法时退回全库过滤
        pool = [c for c in cards_ref.by_id.values()
                if c.type == "MINION" and c.collectible and c.cost == cost
                and c.atk is not None and c.health is not None]
    if not pool:
        return None
    c = (rng or random).choice(pool)
    return Unit(
        card_id=c.id, name=c.name, atk=c.atk, hp=c.health,
        taunt=c.has("TAUNT"), divine=c.has("DIVINE_SHIELD"),
        charge=c.has("CHARGE"), rush=c.has("RUSH"), reborn=c.has("REBORN"),
        windfury=c.has("WINDFURY"), lifesteal=c.has("LIFESTEAL"),
        poisonous=c.has("POISONOUS"), attacks_left=0)


def grant_zhaoshi_card(cards_ref, count: int, rng=None) -> "Card | None":
    """兆示衍生：随机给一张本档费用（2/4/8）的标准随从牌，标成本回合可用生命值打出。"""
    if cards_ref is None:
        return None
    pool = [c for c in cards_ref.standard_pool_by_cost(zhaoshi_cost(count)) if c.is_minion]
    if not pool:
        return None
    return dataclasses.replace(rng.choice(pool) if rng else random.choice(pool), costs_health=True)


@dataclass
class SideState:
    hero_hp: int = 30
    armor: int = 0
    mana: int = 0
    max_mana: int = 0
    deck: list[Card] = field(default_factory=list)
    hand: list[Card] = field(default_factory=list)
    board: list[Unit] = field(default_factory=list)
    fatigue: int = 0
    weapon: Unit | None = None
    hero_class: str = "NEUTRAL"
    hero_power_used: bool = False
    hero_power: "Card | None" = None
    spells_cast: int = 0
    weapon_attacks_left: int = 0     # 英雄本回合还能用武器攻击几次
    hero_atk: int = 0                # 英雄自身攻击力（没有武器也可能是 3，如被加攻）
    hero_attacks_left: int = 0       # 英雄本回合还能攻击几次
    minions_played: int = 0          # 本局已打出的随从数（被动技能计数器用）
    passive_rule: dict = field(default_factory=dict)   # 被动技能的计数规则
    cthun_uses_left: int = 0         # 这回合帝国之眼还能用几次技能
    cthun_used: set = field(default_factory=set)       # 这个克苏恩已经用过的技能
    blood_runes: int = 0             # 本局已打出的鲜血符文数（戈霍恩偷血加成）
    last_rune: dict = field(default_factory=dict)  # 上一张带符文牌的符文向量（腐臭吞噬者变形用）
    has_legendary_quest: bool = False  # 任务牌按「传说牌」计入减费条件
    zhaoshi_count: int = 0            # 本局兆示次数（衍生随从发现费用按此升档）
    glowfly_bottle: int = 0           # 萤光虫群溢出存瓶的数量（虫群 10 只，场上限 7）
    hero_divine: bool = False         # 英雄圣盾：挡一次伤害后消失
    shadowleaf_bottle: int = 0        # 影叶入侵溢出的伤害存瓶
    next_spell_adjacent: bool = False  # 下一个法术会波及相邻随从

    def clone(self) -> "SideState":
        # 用 copy.copy 而不是逐字段重建：以前是手写字段列表，后来加的
        # hero_atk / hero_attacks_left / _cthun_by_unit 全漏了，模拟里英雄攻击、
        # 克苏恩「同一只不能重复选」都会凭空消失，而且没有任何报错。
        c = copy.copy(self)
        c.deck = list(self.deck)
        c.hand = list(self.hand)
        c.board = [u.clone() for u in self.board]
        c.weapon = self.weapon.clone() if self.weapon else None
        c.passive_rule = dict(self.passive_rule)
        c.cthun_used = set(self.cthun_used)
        c._cthun_by_unit = {k: set(v) for k, v in getattr(self, "_cthun_by_unit", {}).items()}
        return c

    @property
    def board_attack(self) -> int:
        return sum(u.atk * u.max_attacks for u in self.board if u.alive and u.atk > 0)

class Board:
    """两方 + 回合信息。side 0 = 我方，side 1 = 对方。"""

    def __init__(self, sides: list[SideState], turn: int = 1, active: int = 0,
                 cards: "CardDB | None" = None, rng: "random.Random | None" = None) -> None:
        self.sides = sides
        self.turn = turn
        self.active = active
        self.log: list[str] = []
        self.cards = cards
        # 随机召唤这类结算的随机源：由调用方（sim 的 run_game）把种子 rng 传进来，
        # 不传就退回全局 random（live 侧从不走 apply_effect，行为不变）
        self.rng = rng

    def clone(self) -> "Board":
        # rng 跟着传：克隆盘面上结算随机召唤时，用的还是同一路随机流
        b = Board([s.clone() for s in self.sides], self.turn, self.active, self.cards, self.rng)
        b.log = list(self.log)
        return b

    def note(self, text: str) -> None:
        self.log.append(text)

    def damage_unit(self, board_side: SideState, unit: Unit, amount: int) -> int:
        dealt = unit.take_damage(amount)
        if not unit.alive and unit in board_side.board:
            board_side.board.remove(unit)
            self._on_death(board_side, unit)
        return dealt

    def destroy_unit(self, board_side: SideState, unit: Unit) -> None:
        """硬移除：消灭/剧毒用，圣盾挡不住。"""
        if unit not in board_side.board:
            return
        unit.alive = False
        unit.hp = 0
        board_side.board.remove(unit)
        self._on_death(board_side, unit)

    def _on_death(self, side: SideState, unit: Unit) -> None:
        card_kw = self.cards.get(unit.card_id) if (self.cards and unit.card_id) else None
        kw_text = ((card_kw.keyword_cn if card_kw else "") or "") + ((card_kw.text or "") if card_kw else "")
        if "复生" in kw_text and not unit.reborn:
            side.board.append(Unit(
                card_id=unit.card_id, name=unit.name,
                atk=unit.atk, hp=1, max_hp=1,
                taunt=unit.taunt, divine=False,
                rush=unit.rush, windfury=unit.windfury,
                lifesteal=unit.lifesteal, poisonous=unit.poisonous,
                mega_windfury=unit.mega_windfury,
                cannot_attack_hero=unit.cannot_attack_hero,
                attacks_left=0, reborn=True,
            ))
            self.note(f"{unit.name} 复生（1 血）")
        """亡语：随从死亡时按卡面结算（目前只处理「召唤」类）。

        不处理的话，斩杀计算会忽略「打死嘲讽后亡语又招出一个嘲讽」，
        把打不穿的场面算成能穿。
        """
        card = self.cards.get(unit.card_id) if (self.cards and unit.card_id) else None
        text = (card.text or "") if card is not None else ""
        if "亡语" not in text:
            return
        eff = parse_effect(card)
        if eff.heal:
            side.hero_hp = min(30, side.hero_hp + eff.heal)
            self.note(f"{unit.name} 的亡语回复 {eff.heal} 点")
        if eff.armor:
            side.armor += eff.armor
        # 亡语抽牌：不往手牌塞占位（会让 legal_actions 崩），直接忽略
        if eff.damage:
            # 亡语伤害打的是「那一方的敌人」——也就是我们
            idx = 0 if side is self.sides[0] else 1
            other = self.sides[1 - idx]
            hits_hero = any(k in text for k in ("所有敌人", "随机分配", "敌方英雄"))
            minions_only = "所有随从" in text and not hits_hero
            if eff.aoe or eff.scope in ("enemy_minions", "enemy_all", "all", "enemy"):
                for u in list(other.board):
                    self.damage_unit(other, u, eff.damage)
                if hits_hero or not minions_only:
                    self.damage_hero(other, eff.damage)
                self.note(f"{unit.name} 的亡语造成 {eff.damage} 点群体伤害")
            else:
                self.damage_hero(other, eff.damage)
                self.note(f"{unit.name} 的亡语对敌方英雄造成 {eff.damage} 点")
        if (eff.summon_atk or eff.summon_hp) and eff.summon_self and not eff.summon_opp:
            for _ in range(max(1, eff.summon_count)):
                if len([u for u in side.board if u.alive]) >= 7:
                    break
                side.board.append(Unit(
                    card_id="", name="亡语召唤物",
                    atk=max(0, eff.summon_atk), hp=max(1, eff.summon_hp),
                    taunt="嘲讽" in text, attacks_left=0,
                ))
            self.note(f"{unit.name} 的亡语召唤了随从")

    def damage_hero(self, side: SideState, amount: int) -> int:
        if side.hero_divine:
            side.hero_divine = False
            return 0            # 英雄圣盾挡一次（和随从 take_damage 同口径）
        absorbed = min(side.armor, amount)
        side.armor -= absorbed
        rest = amount - absorbed
        side.hero_hp = max(0, side.hero_hp - rest)
        return amount

    def apply_effect(self, eff: Effect, caster: SideState, target: Unit | None,
                     card: Card | None = None) -> None:
        """把解释出来的效果作用到场上。caster 是施法方。"""
        foe_side = next(s for s in self.sides if s is not caster)
        my_side = caster

        if eff.choose_one and eff.choices:
            eff = self._pick_choice(my_side, foe_side, eff)

        # 只加血的「手牌中随从 +0/+N」也要生效，所以不能拿 buff_atk 当门闩
        if eff.buff_hand and caster.hand:
            for k, hc in enumerate(caster.hand):
                if hc is not None and getattr(hc, "type", "") == "MINION":
                    try:
                        caster.hand[k] = dataclasses.replace(
                            hc, atk=(hc.atk or 0) + eff.buff_atk,
                            health=(hc.health or 0) + eff.buff_hp)
                    except (TypeError, AttributeError) as exc:
                        # 手牌里混进非 Card 的东西（上面那层 getattr 已经放过它）：
                        # replace 会抛 TypeError，取 atk / health 会抛 AttributeError，
                        # 就这两面；别的异常是真 bug，要炸出来。
                        # 但少算一次 buff 会让手牌估值偏低，静默跳过查不出原因，记一行。
                        logutil.log(f"手牌随从加成失败：{type(exc).__name__}: {exc}")
                    # 「手牌中的随从牌获得+N生命值」是整手牌；漂浮教程那类只点一张随机牌
                    if not eff.buff_hand_all:
                        break

        if eff.set_hp:
            for side_ in (my_side, foe_side):
                for u in side_.board:
                    if u.alive and u.hp > eff.set_hp:
                        u.hp = eff.set_hp
            self.note(f"所有随从生命值变为 {eff.set_hp}")

        # 召唤：summon_self / summon_opp 决定给谁（「为每个玩家召唤」两个都开）
        summon_sides = []
        if eff.summon_self:
            summon_sides.append(my_side)
        if eff.summon_opp:
            summon_sides.append(foe_side)
        if summon_sides and (eff.summon_atk or eff.summon_hp or eff.summon_count > 1):
            for target_side in summon_sides:
                n_summoned = 0
                want = max(1, eff.summon_count)
                # 瓶装萤光：出牌时按存的余量召唤，然后清零
                if card is not None and card.id == "WW_052t2":
                    want = caster.glowfly_bottle or eff.summon_count
                for _ in range(want):
                    if len([u for u in target_side.board if u.alive]) >= 7:
                        break
                    target_side.board.append(Unit(
                        card_id="", name="召唤物",
                        atk=max(0, eff.summon_atk), hp=max(1, eff.summon_hp),
                        attacks_left=0))
                    n_summoned += 1
                # 虫群溢出的萤光虫存瓶，下一张瓶装萤光按这个数召唤
                if card is not None and card.id == "WW_052":
                    caster.glowfly_bottle = eff.summon_count - n_summoned
                elif card is not None and card.id == "WW_052t2":
                    caster.glowfly_bottle = 0
            if eff.buff_atk or eff.buff_hp:
                # 「将你的随从变形」：按卡面顺序，含刚召唤的
                for u in my_side.board:
                    if u.alive:
                        u.atk += eff.buff_atk
                        u.hp += eff.buff_hp
                self.note(f"{len([u for u in my_side.board if u.alive])} 个随从变形 +{eff.buff_atk}/+{eff.buff_hp}")

        if eff.opp_hand_delta:
            keep = max(0, len(foe_side.hand) + eff.opp_hand_delta)
            foe_side.hand = foe_side.hand[:keep]
            # 偷到手里的牌：只记张数（占位 None，下游已做防护）
            if eff.draw:
                my_side.hand.extend([None] * int(eff.draw))
            self.note(f"对手手牌 -{abs(eff.opp_hand_delta)} 张")

        if eff.steal:
            for u in list(foe_side.board):
                if u.alive:
                    if len([v for v in my_side.board if v.alive]) >= 7:
                        break
                    foe_side.board.remove(u)
                    u.attacks_left = 0
                    my_side.board.append(u)
                    self.note(f"夺取了 {u.name} 的控制权")
                    break

        if eff.steal_hp_base:
            total = eff.steal_hp_base + eff.steal_hp_per_blood * caster.blood_runes
            # 生命值最低的敌人：场上随从和英雄一起比，随从按当前 hp
            targets = [(u.hp, u) for u in foe_side.board if u.alive]
            targets.append((foe_side.hero_hp, None))
            _, lowest = min(targets, key=lambda item: item[0])
            if lowest is None:
                self.damage_hero(foe_side, total)
            else:
                self.damage_unit(foe_side, lowest, total)
            my_side.hero_hp = min(30, my_side.hero_hp + total)
            self.note(f"从生命值最低的敌人处偷取 {total} 点生命值")

        if eff.destroy_n:
            # 消灭敌方最低血的几个随从
            pool = sorted((u for u in foe_side.board if u.alive), key=lambda u: u.hp)
            for u in pool[:eff.destroy_n]:
                self.destroy_unit(foe_side, u)

        if eff.destroy:
            sides = (foe_side,) if eff.scope == "enemy_minions" else (my_side, foe_side)
            if eff.scope in ("all_minions", "enemy_minions"):
                for s in sides:
                    for u in list(s.board):
                        if not atk_matches(u.atk, eff.min_atk, eff.min_atk_op):
                            continue
                        self.destroy_unit(s, u)
            elif target is not None:
                if not atk_matches(target.atk, eff.min_atk, eff.min_atk_op):
                    self.note(f"{target.name} 攻击力不满足消灭条件")
                else:
                    owner = foe_side if target in foe_side.board else my_side
                    self.destroy_unit(owner, target)

        if eff.divine_shield:
            if target is not None and target.card_id == "HERO":
                my_side.hero_divine = True   # 圣盾只给自己人：施法方英雄
            elif target is not None:
                target.divine = True

        if eff.arms_adjacent:
            caster.next_spell_adjacent = True

        if eff.transform_bump and target is not None and target in my_side.board + foe_side.board:
            owner = my_side if target in my_side.board else foe_side
            orig = self.cards.get(target.card_id) if self.cards else None
            repl = summon_random_minion((orig.cost if orig else 0) + eff.transform_bump, self.cards)
            if repl is not None:
                repl.uid = target.uid
                repl.attacks_left = target.attacks_left
                owner.board[owner.board.index(target)] = repl
                if len([u for u in my_side.board if u.alive]) < 7:
                    my_side.board.append(repl.clone())
                self.note(f"{target.name} 变形为 {repl.name} 并召唤复制")

        if eff.random_damages:
            # 误炸：按 uid 排固定顺序打三段（避免随机让测试不确定，够模型用）
            pool = sorted(
                [u for u in my_side.board + foe_side.board if u.alive],
                key=lambda u: u.uid)
            for i, dmg in enumerate(eff.random_damages):
                if pool:
                    u = pool[i % len(pool)]
                    self.damage_unit(my_side if u in my_side.board else foe_side, u, dmg)

        if eff.buff_atk or eff.buff_hp or eff.grant_lifesteal:
            if eff.scope == "friendly_leftmost":
                alive = [u for u in my_side.board if u.alive]
                if alive:
                    tgt = alive[0]
                    tgt.atk += eff.buff_atk
                    if eff.grant_lifesteal:
                        tgt.lifesteal = True
                    self.note(f"{tgt.name} 获得 +{eff.buff_atk} 攻及吸血（{eff.duration_turns} 回合）")

        if eff.damage or eff.bonus_only:
            dmg = eff.damage
            # 瓶装影叶：伤害取影叶入侵存的溢出余量，结算后清零
            if card is not None and card.id == "WW_393t":
                dmg = caster.shadowleaf_bottle or eff.damage
                caster.shadowleaf_bottle = 0
            bonus = sum(unit_spell_damage(u, self.cards) for u in caster.board if u.alive)
            if eff.scope in ("target",) and target is not None:
                owner = foe_side if target in foe_side.board else my_side
                if target.card_id == "HERO":
                    self.damage_hero(owner, dmg + bonus)
                else:
                    self.damage_unit(owner, target, dmg + bonus)
            elif eff.scope == "enemy_minions":
                for u in list(foe_side.board):
                    self.damage_unit(foe_side, u, dmg + bonus)
            elif eff.scope == "enemy_all":
                for u in list(foe_side.board):
                    self.damage_unit(foe_side, u, dmg + bonus)
                self.damage_hero(foe_side, dmg + bonus)
            elif eff.scope == "all_minions":
                for s in (my_side, foe_side):
                    for u in list(s.board):
                        self.damage_unit(s, u, dmg + bonus)
            elif eff.scope == "enemy_hero":
                self.damage_hero(foe_side, dmg + bonus)
            elif eff.scope == "random_enemy":
                pool = [u for u in foe_side.board if u.alive]
                if pool:
                    self.damage_unit(foe_side, pool[0], dmg + bonus)
                else:
                    self.damage_hero(foe_side, dmg + bonus)

        if eff.heal:
            if target is not None and target in my_side.board:
                target.heal(eff.heal)
            elif target is not None and target.card_id == "HERO":
                my_side.hero_hp = min(30, my_side.hero_hp + eff.heal)
            else:
                my_side.hero_hp = min(30, my_side.hero_hp + eff.heal)

        # armor 以前只在亡语里结算，普通法术/技能拿到护甲会被静默丢掉
        if eff.armor:
            caster.armor += eff.armor

        # 英雄加攻：本回合英雄本身的攻击力，和武器攻击力取大者生效
        if eff.hero_atk_bonus:
            caster.hero_atk += eff.hero_atk_bonus
            self.note(f"{caster.hero_class} 英雄获得 +{eff.hero_atk_bonus} 攻击力")

        if eff.buff_atk or eff.buff_hp:
            if target is not None and target in my_side.board:
                target.atk += eff.buff_atk
                target.max_hp += eff.buff_hp
                target.hp += eff.buff_hp

        if eff.freeze:
            if eff.scope == "enemy_minions":
                for u in foe_side.board:
                    if u.alive:
                        u.frozen = True
                        u.can_attack_now = False
            elif eff.scope == "all_minions":
                for s in (my_side, foe_side):
                    for u in s.board:
                        if u.alive:
                            u.frozen = True
                            u.can_attack_now = False
            elif eff.scope == "enemy_all":
                for u in foe_side.board:
                    if u.alive:
                        u.frozen = True
                        u.can_attack_now = False
            elif target is not None and target.alive:
                target.frozen = True
                target.can_attack_now = False

        for _ in range(eff.draw):
            self.draw(caster)

        if eff.draw_n:
            for _ in range(eff.draw_n):
                drawn = self.draw(caster)
                if drawn is not None and eff.draw_discount:
                    # 抽到的牌减费：按对象身份定位手牌里的那张
                    for k, card in enumerate(caster.hand):
                        if card is drawn:
                            caster.hand[k] = dataclasses.replace(
                                card, cost=max(0, (card.cost or 0) - eff.draw_discount))
                            break

        if eff.summon_costs and not eff.summon_n:
            # 一牌多费用：按表里的费用顺序各召唤一个真实随从
            for cost in eff.summon_costs:
                if len([u for u in my_side.board if u.alive]) >= 7:
                    break
                unit = summon_random_minion(cost, self.cards, self.rng)
                my_side.board.append(unit or Unit(
                    card_id="", name="召唤物", atk=max(1, cost),
                    hp=max(1, cost), attacks_left=0))

        if eff.summon_n:
            atk = max(1, eff.summon_cost)
            hp = max(1, eff.summon_cost)
            for _ in range(eff.summon_n):
                if len([u for u in my_side.board if u.alive]) >= 7:
                    break
                # 真实卡池按费用抽；抽不到（该费无随从）才回落身材占位
                unit = summon_random_minion(eff.summon_cost, self.cards, self.rng)
                my_side.board.append(unit or Unit(
                    card_id="", name="召唤物", atk=atk, hp=hp, attacks_left=0))

    def _pick_choice(self, side, other, eff):
        """抉择：空场跳过需要敌方随从的分支，否则取价值最高的一支。"""
        enemy_empty = not other.board
        usable = [c for c in eff.choices
                  if not (enemy_empty and (c.destroy or (c.damage and not c.aoe)))]
        return max(usable or list(eff.choices), key=lambda c: (
            c.destroy * 3 + c.summon_count * 2 + c.summon_atk + c.summon_hp
            + c.damage + c.buff_atk + c.buff_hp + c.heal + c.draw))

    def draw(self, side: SideState) -> Card | None:
        if side.deck:
            card = side.deck.pop(0)
            if len(side.hand) < 10:
                side.hand.append(card)
            return card
        side.fatigue += 1
        self.damage_hero(side, side.fatigue)
        self.note(f"疲劳伤害 {side.fatigue}")
        return None
