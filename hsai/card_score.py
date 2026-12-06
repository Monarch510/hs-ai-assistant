"""阶段一单卡评分：牌面（费用 + 效果）在真空里的价值。

只给牌打分，不读局面。局面好坏仍由 evaluate() 负责。
输出四基准向量 + 原始贡献清单——阶段二直接按时间筛选贡献，不重算效果。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .cards import Card
from .model_effects import parse_effect

AXES = ("场面", "资源", "伤害", "治疗")

# 时间类型：修饰「这条效果何时兑现、持续多久」，不是第五个分值分量
INSTANT = "即时"
RECURRING = "连续"
DELAY = "延迟"
GLOBAL = "全局"

# 默认四基准权重（可学习旋钮；阶段二可用局势权重覆盖）
DEFAULT_AXIS_WEIGHTS: dict[str, float] = {
    "场面": 1.0,
    "资源": 1.0,
    "伤害": 1.0,
    "治疗": 1.0,
}

# 全局光环的「预期受益单位数」：场上通常 3 个友方单位能吃到
_GLOBAL_BENEFICIARIES = 3

_RECURRING_RE = re.compile(r"(?:连续|每回合持续|持续)(\d+)?\s*回合")
_PER_TURN_RE = re.compile(r"每回合")
_DELAY_RE = re.compile(r"(\d+)?\s*回合后")
_GLOBAL_WORDS = ("光环", "常驻", "你的其他随从", "其他随从获得")


@dataclass(frozen=True)
class Contribution:
    """一条效果贡献：基准、数值、时间类型、回合数 N。"""

    axis: str
    value: float
    time: str
    n: int = 0


def _time_of(text: str, mechanics: tuple[str, ...]) -> tuple[str, int]:
    """从卡面文本 + 关键字推这条效果的时间类型与 N。"""
    if "AURA" in mechanics or any(w in text for w in _GLOBAL_WORDS):
        return GLOBAL, 0
    m = _RECURRING_RE.search(text)
    if m:
        return RECURRING, int(m.group(1) or 2)
    if _PER_TURN_RE.search(text):
        return RECURRING, 2
    m = _DELAY_RE.search(text)
    if m:
        return DELAY, int(m.group(1) or 1)
    return INSTANT, 0


def _scale(value: float, time: str, n: int) -> float:
    """时间乘除：连续乘 N、全局乘受益数、延迟不乘、即时原值。"""
    if time == RECURRING:
        return value * n
    if time == GLOBAL:
        return value * _GLOBAL_BENEFICIARIES
    return value


def _effect_contributions(card: Card, time: str, n: int) -> list[Contribution]:
    """把 Effect 字段翻成贡献。字段优先，文本正则已在 parse_effect 里做过。"""
    eff = parse_effect(card)
    raw: list[tuple[str, float]] = []

    # 场面：buff 攻血、召唤身材、消灭/夺取随从
    if eff.buff_atk or eff.buff_hp:
        raw.append(("场面", float(eff.buff_atk + eff.buff_hp)))
    if eff.summon_atk or eff.summon_hp:
        cnt = max(1, eff.summon_count or 1)
        raw.append(("场面", float((eff.summon_atk + eff.summon_hp) * cnt)))
    if eff.destroy or eff.steal or eff.set_hp:
        raw.append(("场面", 2.0))
    if eff.freeze:
        raw.append(("场面", 0.5))

    # 资源：抽牌、发现、加费、降费、偷牌、手牌增益
    if eff.draw:
        raw.append(("资源", float(eff.draw)))
    if eff.discover:
        raw.append(("资源", float(eff.discover)))
    if eff.mana:
        raw.append(("资源", float(eff.mana)))
    if eff.cost_delta_self < 0:
        raw.append(("资源", float(-eff.cost_delta_self) * 0.5))
    if eff.cost_delta_opp > 0:
        raw.append(("资源", float(eff.cost_delta_opp)))
    if eff.opp_hand_delta < 0:
        raw.append(("资源", float(-eff.opp_hand_delta)))
    if eff.buff_hand:
        raw.append(("资源", float(eff.buff_atk + eff.buff_hp or 1)))

    # 伤害：直伤 + 英雄加攻（斩杀口径）
    if eff.damage:
        raw.append(("伤害", float(eff.damage)))
    if eff.hero_atk_bonus:
        raw.append(("伤害", float(eff.hero_atk_bonus)))

    # 治疗：治疗 + 护甲（都算续命）
    if eff.heal:
        raw.append(("治疗", float(eff.heal)))
    if eff.armor:
        raw.append(("治疗", float(eff.armor)))

    return [Contribution(axis, _scale(v, time, n), time, n) for axis, v in raw]


def score_card(card: Card) -> tuple[dict[str, float], list[Contribution]]:
    """给一张牌打分，返回 (四基准向量, 贡献清单)。不读局面。"""
    text = card.text or ""
    time, n = _time_of(text, tuple(card.mechanics or ()))

    contribs = _effect_contributions(card, time, n)

    # 随从身材本身就是场面价值，且站场是即时的——不随效果的时间类型打折
    if card.type == "MINION" and (card.atk or card.health):
        contribs.append(Contribution("场面", float(card.atk + card.health), INSTANT, 0))

    vec = {axis: sum(c.value for c in contribs if c.axis == axis) for axis in AXES}
    return vec, contribs


def effect_strength(card: Card) -> dict[str, float]:
    """score_card 的便捷包装：只要四基准向量。"""
    return score_card(card)[0]


def scalar(vec: dict[str, float], weights: dict[str, float] | None = None) -> float:
    """合成标量 = 向量 · 权重。给现有只认一个数的消费端用。"""
    w = {**DEFAULT_AXIS_WEIGHTS, **(weights or {})}
    return sum(vec.get(axis, 0.0) * w.get(axis, 0.0) for axis in AXES)


def efficiency(card: Card, weights: dict[str, float] | None = None) -> float:
    """费用效率 = 效果强度 ÷ (费用+1)。一强一省，不与强度重复计分。"""
    return scalar(effect_strength(card), weights) / (max(0, card.cost) + 1)


# 阶段二：12 类标签 → 四基准。复用 tag_weights()，不另造局势层。
_AXIS_TAGS: dict[str, tuple[str, ...]] = {
    "场面": ("站场", "增益", "保护", "减益"),
    "资源": ("资源", "抽牌"),
    "伤害": ("斩杀", "单解", "群解"),
    "治疗": ("治疗", "护甲"),
}


def _situation_weights(s) -> dict[str, float]:
    """局势 → 四基准权重：把 tag_weights() 的 12 类聚合过来。

    取平均而非求和，避免「场面占 4 类」天然比「治疗占 2 类」权重大。
    快攻/控制的方向已由 tag_weights 的 our_aggro/our_control 信号体现，不再叠加。
    """
    from .tag_weights import tag_weights

    tw = tag_weights(s)
    return {
        axis: sum(tw[t] for t in tags) / len(tags)
        for axis, tags in _AXIS_TAGS.items()
    }


def context_score(card: Card, s) -> float:
    """阶段二：一张牌在当前局势下的综合分 = 四基准向量 · 局势权重。"""
    vec, _ = score_card(card)
    w = _situation_weights(s)
    return sum(vec[axis] * w[axis] for axis in AXES)


# 单卡分在三套建议里的默认强度。装配层读配置，坏/缺文件回退到这个值。
# 底层纯函数签名仍是 0.0，保护精确数值测试的锚点。
DEFAULT_CARD_POWER_SCALE = 1.0

__all__ = [
    "AXES", "INSTANT", "RECURRING", "DELAY", "GLOBAL",
    "DEFAULT_AXIS_WEIGHTS", "DEFAULT_CARD_POWER_SCALE", "Contribution",
    "score_card", "effect_strength", "scalar", "efficiency", "context_score",
]
