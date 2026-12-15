"""斩杀检测：这回合能不能弄死对面。"""

from __future__ import annotations

from typing import Any

from .cards import CardDB
from .model import Board, can_hit_face, hero_power_effect, is_passive_hero_power, parse_effect
from .model_effects import unit_spell_damage
from .policy_actions import Action, apply_action, effective_cost, legal_actions


def max_face_damage(board: Board, side: int, cards: CardDB | None = None) -> dict[str, Any]:
    """估算本回合能打到对面脸上的最大伤害（已考虑嘲讽与费用）。"""
    me, foe = board.sides[side], board.sides[1 - side]
    taunts = [u for u in foe.board if u.alive and u.taunt]

    # 攻击是「整段」消耗的：一个 8/8 撞 2/5 嘲讽，溢出的 3 点不会转到脸上。
    # 所以不能简单用「总攻击力 - 嘲讽血量」，要把攻击段一个个分配出去。
    swings: list[int] = []
    for u in me.board:
        if not u.alive or u.atk <= 0 or u.frozen or u.attacks_left <= 0 or u.dormant:
            continue
        # 突袭刚入场 / 卡面写明无法攻击英雄：这两类本回合只能打随从，
        # 否则「能斩杀」会虚报；这里和 legal_actions 的口径必须一致
        if u.rush_only or u.cannot_attack_hero:
            continue
        hits = min(u.max_attacks, u.attacks_left)
        swings.extend([u.atk] * hits)
    # 英雄自己也是攻击者：有武器时 hero_atk 通常已经等于武器攻击力，
    # 取 max 而不是相加，否则同一把武器会被算两次。
    weapon_atk = me.weapon.atk if (me.weapon and (me.weapon.hp or 0) > 0) else 0
    hero_atk = max(me.hero_atk, weapon_atk)
    if hero_atk > 0 and not (me.weapon is not None and me.weapon.cannot_attack_hero):
        # 0 次表示本回合已经打过，不能当成「未知按 1 次算」
        n_swings = max(0, me.hero_attacks_left)
        if me.weapon is not None:
            # 有武器就按耐久夹次数：advisor 的 hero_atk 已含武器攻击力，
            # 不能靠 weapon_atk > hero_atk 判断（那个比较恒 False，碎刀也会算成两段）
            durability = max(0, me.weapon.hp)
            swings.extend([hero_atk] * min(n_swings, durability))
            # 刀碎（耐久 0）之后英雄还能再挥：apply_action 同口径会把武器加成
            # 从 hero_atk 里退掉，那一次只剩 hero_atk - 武器攻击力
            tail = max(0, hero_atk - me.weapon.atk)
            if tail:
                swings.extend([tail] * max(0, n_swings - durability))
        else:
            swings.extend([hero_atk] * n_swings)

    attack = sum(swings)
    taunt_hp = sum((3 if u.divine else u.hp) for u in taunts)
    # 拆墙和实战同一套结算：逐段把最小的攻击喂给嘲讽，圣盾自然只吃一次破盾段，
    # 亡语新召唤的嘲讽在下一轮重取时进墙。剩下没用掉的攻击段才打脸。
    db = cards if cards is not None else board.cards
    work = board.clone()
    work.cards = db
    foe_board = work.sides[1 - side]
    remaining = sorted(swings)
    while remaining:
        walls = [u for u in foe_board.board if u.alive and u.taunt]
        if not walls:
            break
        wall = min(walls, key=lambda u: 3 if u.divine else u.hp)
        # 圣盾吃任意一段就能破，用最小的；否则挑刚好够破墙的最小段，大段留给脸
        if wall.divine:
            idx = 0
        else:
            killers = [i for i, seg in enumerate(remaining) if seg >= wall.hp]
            idx = killers[0] if killers else 0
        work.damage_unit(foe_board, wall, remaining.pop(idx))
    usable = sum(remaining)

    spell_dmg = 0
    mana = me.mana
    face_spells: list[str] = []
    # 场上法伤对每张直伤法术都加成，和 apply_action / model.apply_effect 同口径
    bonus = sum(unit_spell_damage(u, db) for u in me.board if u.alive)
    # 手牌少，穷举子集挑「这回合买得起、伤害最大」的一组，别按费用升序贪心
    pool: list[tuple[int, int, str]] = []
    for card in me.hand:
        if card is None or not card.is_spell:
            continue
        eff = parse_effect(card)
        is_face = can_hit_face(eff, any(u.alive for u in foe.board))
        # 斩杀口径必须和 legal_actions / apply_action 一致，否则条件减费的直伤牌
        # 能打却按原费进不了斩杀
        net = effective_cost(card, board, side, db) - (eff.mana or 0)
        if is_face:
            pool.append((net, eff.damage + bonus, card.name))
            face_spells.append(card.name)
        elif eff.mana:
            pool.append((net, 0, card.name))
    # 手牌可能被日志短暂喂成十好几张，子集穷举会指数爆炸；按法力做 0/1 背包。
    # net<=0 的牌（加费牌、免费直伤）只回费/增伤，没有不选的理由，先全纳入。
    forced_net = forced_dmg = 0
    items: list[tuple[int, int]] = []
    for net, dmg, _name in pool:
        if net <= 0:
            forced_net += net
            forced_dmg += dmg
        else:
            items.append((net, dmg))
    budget = max(0, mana - forced_net)
    dp = [0] * (budget + 1)
    spent = [0] * (budget + 1)
    for net, dmg in items:
        for c in range(budget, net - 1, -1):
            cand = dp[c - net] + dmg
            if cand > dp[c]:
                dp[c] = cand
                spent[c] = spent[c - net] + net
    spell_dmg = forced_dmg + dp[budget]
    mana -= forced_net + spent[budget]

    hp_name, hp_cost, hp_eff = hero_power_effect(me.hero_class, me.hero_power)
    hero_power = 0
    if (not is_passive_hero_power(me.hero_power) and not me.hero_power_used
            and mana >= hp_cost
            and can_hit_face(hp_eff, any(u.alive for u in foe.board))):
        hero_power = hp_eff.damage

    total = usable + spell_dmg + hero_power
    need = foe.hero_hp + foe.armor
    return {
        "attack": attack,
        "taunt_block": taunt_hp,
        "spell": spell_dmg,
        "hero_power": hero_power,
        "damage": total,
        "need": need,
        "lethal": total >= need and need > 0,
        "has_taunt": bool(taunts),
        "face_spells": face_spells,
    }

def _lethal_sequence(board: Board, side: int, cards: CardDB) -> list[Action] | None:
    """如果能斩杀，直接贪心拼出一条「真的能打死」的出牌顺序。

    为什么不交给 plan_turn 的评分搜索：评分里「有斩杀」是个阶跃加分，
    每打一下「还能不能斩杀」都会翻一次，导致它打一下就停（这正是之前的 bug）。
    斩杀是确定性问题，直接用伤害当目标函数更可靠。
    """
    work = board.clone()
    work.active = side
    seq: list[Action] = []
    # 加费牌（幸运币）打出即回费、没有别的代价，先全打掉当铺垫；
    # 否则贪心会先选「当步有伤害」的英雄技能，把后面买得起的斩杀法术挤掉。
    # 只铺垫「本回合净赚/不亏法力」的：野性成长这类净 -1 的先打只会让买不起的牌更买不起。
    for _ in range(len(work.sides[side].hand)):
        hand = work.sides[side].hand
        mana_idx = next(
            (i for i, card in enumerate(hand)
             if card is not None and card.is_spell and card.cost <= work.sides[side].mana
             and (parse_effect(card).mana or 0) - card.cost >= 0
             and (parse_effect(card).mana or 0) > 0),
            None,
        )
        if mana_idx is None:
            break
        act = Action("play", card_idx=mana_idx, cost=hand[mana_idx].cost)
        seq.append(act)
        work = apply_action(work, side, act, cards)
    for _ in range(12):
        foe = work.sides[1 - side]
        if foe.hero_hp <= 0:
            break
        best: tuple[float, Action, Board] | None = None
        for act in legal_actions(work, side, cards):
            if act.kind == "end":
                continue
            nb = apply_action(work, side, act, cards)
            nf = nb.sides[1 - side]
            dealt = (foe.hero_hp + foe.armor) - (nf.hero_hp + nf.armor)
            taunts_before = sum(1 for u in foe.board if u.alive and u.taunt)
            taunts_after = sum(1 for u in nf.board if u.alive and u.taunt)
            score = dealt * 10 + (taunts_before - taunts_after) * 4 + (1000 if nf.hero_hp <= 0 else 0)
            if best is None or score > best[0]:
                best = (score, act, nb)
        if best is None or best[0] <= 0:
            break
        seq.append(best[1])
        work = best[2]

    return seq if work.sides[1 - side].hero_hp <= 0 else None
