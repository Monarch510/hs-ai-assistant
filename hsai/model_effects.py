"""卡牌效果解释：把卡面文本翻译成可执行的 Effect。

依赖只有 .cards.Card 和标准库；不顶层 import 门面（会成环）。
需要读门面上会被 mock.patch 覆盖的规则表时，在函数内部延迟回查。
"""

from __future__ import annotations

import re
import dataclasses
from dataclasses import dataclass, field
from typing import Any

from .cards import Card

# 中文数字（只到十，抽牌/召唤够用了）
_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

_CN_NUM_EXTRA = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5}

_CHOICE_SPLIT_RE = re.compile(r"[；;]\s*或者[，,]?\s*|[。.]\s*或者[，,]?\s*|[；;]\s*或[，,]?\s*")
_CHOICE_HEAD_RE = re.compile(r"^\s*抉择[:：]\s*")


def _pattern_effect(text: str, raw_text: str = "") -> "Effect | None":
    """按表里的顺序匹配；更具体的规则排在前面，命中的字段不会被后面的覆盖。"""
    # 规则表放在门面上，且会被 mock.patch 覆盖赋值，必须运行时回查，不能用本地全局副本
    from . import model
    table = model.effect_table().get("patterns") or []
    hit = None
    written: set[str] = set()      # 已经由更靠前的规则写过的字段
    for pat in table:
        # no_placeholder 守卫：卡面有 {0}/{1} 占位符时跳过，别把默认替换值 4 当成真值
        if pat.get("guard") == "no_placeholder" and "{0}" in (raw_text or ""):
            continue
        m = re.search(pat.get("regex", ""), text or "")
        if not m:
            continue
        def _subst(raw: Any) -> Any:
            # -$1 表示「取捕获值再取负」：减费规则要用，否则负号会被 _as_int 吃掉
            if isinstance(raw, str) and raw.lstrip("-").startswith("$"):
                neg = raw.startswith("-")
                key = raw.lstrip("-")[1:]
                idx = int(key[2:] if key.startswith("cn") else key)
                # 规则表可能被 mock 改过（同名规则正则组数变了）；引用不存在的组时
                # 降级为 0，别让一条坏规则把整个卡库的 parse 打崩
                if idx > m.re.groups:
                    return 0
                if key.startswith("cn"):
                    token = m.group(idx)
                    v = _CN_NUM_EXTRA.get(token, 1)
                else:
                    v = int(m.group(idx))
                return -v if neg else v
            return raw

        eff = hit or Effect()
        for field_name, raw in (pat.get("effect") or {}).items():
            # 列表值（一牌多费用）逐元素替换，标量保持原样
            value = [_subst(x) for x in raw] if isinstance(raw, list) else _subst(raw)
            if field_name in ("scope",):
                eff.scope = str(value)
            elif field_name == "aoe":
                eff.aoe = bool(value)
            # 按「谁写过」判断，不看字段默认值：summon_count 默认 1、summon_self 默认 True，
            # 用真值判断会让这些字段永远写不进去
            elif field_name not in written:
                setattr(eff, field_name, value)
                written.add(field_name)
        hit = eff
    return hit


# 卡面富文本里「点」和「伤害」之间可能带换行（背刺「造成$2点\n伤害」），\s* 兼容
_DMG_AMOUNT_RE = re.compile(r"造成\s*(\d+)点\s*伤害")
# 兆示{0}。连击：造成3点伤害——整句被 {0} 占位守卫跳过，连击那半的真值由表规则补
_COMBO_DAMAGE_RE = re.compile(r"连击[:：]\s*造成\s*(\d+)点\s*伤害")
_HEAL_RE = re.compile(r"恢复(\d+)点生命值")
_BUFF_RE = re.compile(r"获得\+(\d+)/\+(\d+)")
_SUMMON_RE = re.compile(r"召唤(?:一个)?(\d+)/(\d+)")
_DRAW_RE = re.compile(r"抽(一张|两张|三张|四张|\d+张)牌")
_SPELL_DAMAGE_RE = re.compile(r"法术伤害\+(\d+)")
_DESTROY_ATK_RE = re.compile(r"攻击力(大于|小于)(或等于)?(\d+)")
_DESTROY_ATK_EQ_RE = re.compile(r"攻击力为(\d+)")


def _destroy_atk_condition(text: str) -> tuple[int, str]:
    """条件消灭的门槛与方向；方向丢了会把「小于」当「大于」用。"""
    if m := _DESTROY_ATK_RE.search(text):
        op = ("<" if m.group(1) == "小于" else ">") + ("=" if m.group(2) else "")
        return int(m.group(3)), op
    if m := _DESTROY_ATK_EQ_RE.search(text):
        return int(m.group(1)), "=="
    return 0, ">="


def atk_matches(atk: int, threshold: int, op: str) -> bool:
    """条件消灭的攻击力判定；threshold=0 表示不限。"""
    if not threshold:
        return True
    return {
        ">": atk > threshold, ">=": atk >= threshold,
        "<": atk < threshold, "<=": atk <= threshold,
        "==": atk == threshold,
    }.get(op, False)


def spell_damage_from_card(card) -> int:
    """卡面「法术伤害+N」的加成；只写了字样没写数字按 1 算。"""
    text = (card.text or "") if card is not None else ""
    if "法术伤害" not in text:
        return 0
    m = _SPELL_DAMAGE_RE.search(text)
    return int(m.group(1)) if m else 1


def unit_spell_damage(unit, cards) -> int:
    """场上法伤：字段优先，日志视图里只有 card_id 时回查卡面文本。"""
    if unit.spell_damage:
        return unit.spell_damage
    card = cards.get(unit.card_id) if (cards and unit.card_id) else None
    return spell_damage_from_card(card)


def can_hit_face(eff: "Effect", has_enemy_minions: bool = False) -> bool:
    """效果能否打到对面英雄：法术与英雄技能共用一套口径，别各判各的。"""
    if not eff.damage or getattr(eff, "minion_only", False):
        return False
    if eff.scope in ("target", "enemy_hero", "enemy_all"):
        return True
    # 随机打敌人时，只有场上没随从才会落到脸上
    return eff.scope == "random_enemy" and not has_enemy_minions


def _num(token: str) -> int:
    token = token.rstrip("张")
    if token.isdigit():
        return int(token)
    return _CN_NUM.get(token, 1)


@dataclass
class Effect:
    """从卡牌文本里解释出来的效果（近似）。"""

    damage: int = 0
    scope: str = "target"  # target | enemy_minions | all_minions | enemy_all | enemy_hero | random_enemy | friendly
    minion_only: bool = False  # 写明「对一个随从造成N点」——只能打随从，不能当直伤打脸
    draw: int = 0
    heal: int = 0
    buff_atk: int = 0
    buff_hp: int = 0
    hero_atk_bonus: int = 0  # 本回合给英雄的攻击力（怒火/重塑之砧等）
    destroy: bool = False
    steal: bool = False       # 夺取控制权
    pending_buff: int = 0     # 延迟加成：下一个随从 +N/+N（玛维）
    buff_hand: bool = False   # 顺带 buff 手牌里的随从
    buff_hand_all: bool = False  # 手牌里的随从「全部」吃到（否则只点一张随机牌）
    summon_self: bool = True  # 召唤给施法方
    summon_opp: bool = False  # 召唤给对方（「为每个玩家召唤」）
    opp_hand_delta: int = 0   # 对手手牌张数变化（偷牌为负）
    set_hp: int = 0           # 把随从血量设为固定值（生而平等）
    min_atk: int = 0          # 群体消灭的攻击力门槛（0 表示不限）
    min_atk_op: str = ">="    # 门槛方向：>= | <= | > | < | ==（默认兼容旧用例）
    freeze: bool = False
    summon_atk: int = 0
    summon_hp: int = 0
    summon_count: int = 1   # 一次召唤几个
    mana: int = 0            # 本回合获得的法力（例如幸运币）
    cost_delta_self: int = 0  # 我方手牌费用变化（负数=变便宜）
    cost_delta_opp: int = 0   # 敌方手牌费用变化（正数=变贵）
    armor: int = 0           # 获得护甲（战士/德鲁伊英雄技能）
    steal_hp_base: int = 0   # 从最低血敌人偷血的基础值
    steal_hp_per_blood: int = 0  # 每打出一个鲜血符文的加成
    cost_if_legendary: int = 0  # 控制传说牌时的本牌费用（0 表示无条件）
    destroy_n: int = 0       # 消灭 n 个敌方随从（腐臭吞噬者变体）
    draw_n: int = 0          # 抽 n 张牌并减费（腐臭吞噬者冰霜变体）
    draw_discount: int = 0   # 抽到的牌减费多少
    summon_n: int = 0        # 召唤几个（腐臭吞噬者邪术变体）
    summon_cost: int = 0     # 召唤物的费用
    summon_cost_growth: int = 0  # 每在手里过一回合，召唤物费用 +N
    summon_costs: list[int] = field(default_factory=list)  # 一牌多费用：各召唤一个同费随从
    divine_shield: bool = False   # 给目标随从/英雄圣盾
    bonus_only: bool = False      # 基础 0 伤害，仅靠法术伤害加成（蛇油）
    random_damages: tuple[int, ...] = ()  # 依次打随机随从的多段伤害（误炸 3/2/1）
    grant_lifesteal: bool = False  # 给目标随从吸血（警务光环）
    duration_turns: int = 0       # 光环持续回合（仅 note，不参与结算）
    transform_bump: int = 0       # 变形为费用 +N 的随从并复制（统一着装）
    arms_adjacent: bool = False   # 本回合下一个法术波及相邻随从（电流导联）
    discover: int = 0        # 发现/获取几张：0 没有，1 一张，2 拿两张（表里也写数字）
    discover_cost: int = 0   # 发现随从的消耗档位（兆示衍生随从）
    zhaoshi_tier: bool = False  # 发现消耗随兆示次数翻倍
    aoe: bool = False
    known: bool = True
    note: str = ""
    choose_one: bool = False
    choices: tuple = ()

    def is_empty(self) -> bool:
        """有没有需要结算的实质动作。战吼翻倍闸门用它，别只认 damage/buff/heal/draw。"""
        return not (
            self.damage or self.draw or self.heal or self.buff_atk or self.buff_hp
            or self.hero_atk_bonus or self.destroy or self.steal or self.opp_hand_delta
            or self.set_hp or self.freeze or self.summon_atk or self.summon_hp
            or self.summon_count > 1 or self.mana or self.armor or self.discover
            or self.steal_hp_base or self.cost_if_legendary
            or self.destroy_n or self.draw_n or self.summon_n or self.summon_costs
            or self.divine_shield or self.random_damages or self.grant_lifesteal
            or self.transform_bump or self.arms_adjacent
        )


# 腐臭吞噬者按上一张符文牌的符文向量变形；键是 (血, 冰, 邪)，值是变体卡号
_DEVOURER_VARIANTS = {
    (1, 0, 0): "BE_781T2", (2, 0, 0): "BE_781T3", (3, 0, 0): "BE_781T4",
    (0, 1, 0): "BE_781T5", (0, 2, 0): "BE_781T6", (0, 3, 0): "BE_781T7",
    (0, 0, 1): "BE_781T8", (0, 0, 2): "BE_781T9", (0, 0, 3): "BE_781T10",
    (1, 1, 0): "BE_781T11", (1, 0, 1): "BE_781T12",
    (2, 1, 0): "BE_781T13", (2, 0, 1): "BE_781T14",
    (1, 2, 0): "BE_781T15", (1, 0, 2): "BE_781T16",
    (0, 1, 1): "BE_781T17", (0, 2, 1): "BE_781T18", (0, 1, 2): "BE_781T19",
    (1, 1, 1): "BE_781T1",
}


def zhaoshi_cost(count: int) -> int:
    """兆示衍生随从的发现费用：2 费起，兆示两次后 4 费，四次后 8 费。"""
    if count >= 4:
        return 8
    if count >= 2:
        return 4
    return 2


def devourer_variant_id(rune: dict) -> str | None:
    """按符文向量返回腐臭吞噬者的变体卡号；没有符文/不认识的向量不变形。"""
    if not rune:
        return None
    key = tuple(int(rune.get(k, 0) or 0) for k in ("blood", "frost", "unholy"))
    return _DEVOURER_VARIANTS.get(key)


def _as_int(v) -> int:
    """把规则里的值转成整数；转不了就当 0（防止字符串混进数值字段）。"""
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        m = re.search(r"-?\d+", v)
        return int(m.group(0)) if m else 0
    return 0


def warden_buff(unit, cards_ref) -> int:
    """场上的「在你使用一张随从牌后，使其获得+X/+X并休眠」光环，返回 X。"""
    if cards_ref is None or unit is None or not getattr(unit, "card_id", ""):
        return 0
    card = cards_ref.get(unit.card_id)
    text = (card.text if card else "") or ""
    if "使用一张随从牌后" not in text or "休眠" not in text:
        return 0
    eff = parse_effect(card)
    return int(eff.pending_buff or 0) or 3


class _TextCard:
    """把同一张卡换成另一段文本，供抉择分支递归解析。"""

    def __init__(self, card, text):
        self.id = getattr(card, "id", "")
        self.name = getattr(card, "name", "")
        self.cost = getattr(card, "cost", 0)
        self.card_class = getattr(card, "card_class", "")
        self.type = getattr(card, "type", "")
        self.text = text


def _choice_value(eff):
    return (eff.destroy * 3 + eff.summon_count * 2 + eff.summon_atk + eff.summon_hp
            + eff.buff_atk + eff.buff_hp + eff.heal + eff.damage + eff.draw)


def _representative(parsed):
    """扁平字段取价值最高那一支，老代码不会看到两支拼起来的混合值。"""
    rep = dataclasses.replace(max(parsed, key=_choice_value))
    # summon_self 默认是 True，代表支没有召唤内容时清掉，别让扁平字段看起来既消灭又召唤
    if not (rep.summon_atk or rep.summon_hp or rep.summon_count > 1 or rep.summon_n or rep.summon_costs):
        rep.summon_self = False
    return rep


def parse_effect(card: Card) -> Effect:
    """把卡牌文本翻译成可执行效果。识别不出来就 known=False。"""
    # 数据里的文本带富文本标记：`造成$3点伤害`、`<b>战吼：</b>`，先去干净再匹配
    raw_text = card.text or ""
    # 升级/抉择类牌的占位符 {0} {1}：具体数值由对局选项决定，卡面上只是占位；
    # 替换成常见值4让内置/表驱动正则有数可抓（伤害字段另有"{0}"守卫，不吃这个默认值）
    text = re.sub(r"\{\d+\}", "4", re.sub(r"<[^>]+>", "", raw_text).replace("$", "").replace("#", ""))
    if "抉择" in text:
        parts = [p for p in _CHOICE_SPLIT_RE.split(_CHOICE_HEAD_RE.sub("", text)) if p.strip()]
        if len(parts) >= 2:
            parsed = [parse_effect(_TextCard(card, p)) for p in parts]
            rep = _representative(parsed)
            rep.choose_one = True
            rep.choices = tuple(parsed)
            rep.known = True
            return rep
    eff = Effect()
    if not text:
        eff.known = card.type != "SPELL"
        return eff

    # 无伤害的冻结/消灭也要带范围，否则 apply 只盯 target 会把「冻结所有」冻一个
    if not _DMG_AMOUNT_RE.search(text):
        if "所有敌人" in text:
            eff.scope = "enemy_all"
        elif "所有敌方随从" in text or "所有其他随从" in text:
            eff.scope = "enemy_minions"
        elif "所有随从" in text:
            eff.scope = "all_minions"

    # 伤害数值若是占位符 {0}（升级/抉择牌），不是定值：跳过，让表驱动按牌名给近似值，
    # 避免把占位符默认值误当成真实伤害打到全库同类牌上
    if (m := _DMG_AMOUNT_RE.search(text)) and "{0}" not in raw_text:
        eff.damage = int(m.group(1))
        eff.bonus_only = eff.damage == 0  # 蛇油：基础 0 伤害，只靠法术伤害加成
        eff.aoe = "所有" in text
        if "所有随从" in text:
            eff.scope = "all_minions"
        elif "所有敌方随从" in text or "对所有敌方" in text:
            eff.scope = "enemy_minions"
        elif "所有敌人" in text:
            eff.scope = "enemy_all"
        elif "随机" in text and "敌人" in text:
            eff.scope = "random_enemy"
        elif "敌方英雄" in text:
            eff.scope = "enemy_hero"
        else:
            eff.scope = "target"
        if eff.scope == "target":
            # 「对一个随从造成N点」只能打随从。看每个伤害分句的目标词：
            # 出现角色/敌人/英雄就是能打脸的（敌人含英雄），只有随从才算锁死。
            face_words = ("角色", "敌人", "英雄", "对手")
            clauses = [
                re.split(r"[。！？，、；\n]", text[:dm.start()])[-1]
                for dm in _DMG_AMOUNT_RE.finditer(text)
            ]
            if any("随从" in c for c in clauses) and not any(
                any(w in c for w in face_words) for c in clauses
            ):
                eff.minion_only = True
    # 腐臭吞噬者变体：新增字段单独结算，别抢通用「消灭一个」「抽牌」规则的目标语义
    if m := re.search(r"消灭([一二两三])个敌方随从", text):
        eff.destroy_n = _CN_NUM.get(m.group(1), 1)
    if m := re.search(r"抽([一二两三])张牌，其法力值消耗减少（(\d+)）点", text):
        eff.draw_n = _CN_NUM.get(m.group(1), 1)
        eff.draw_discount = int(m.group(2))
    # 偷血（戈霍恩）：基础值固定，每使用一个鲜血符文再 +1（符文数由 state 累计）
    if m := re.search(r"从生命值最低的敌人处偷取总计(\d+)点生命值", text):
        eff.steal_hp_base = int(m.group(1))
        eff.steal_hp_per_blood = 1 if "你每使用一个鲜血符文都会提高" in text else 0
    # 条件减费：控制传说牌时本牌变为固定费用（文本已去 <b> 标签）
    if m := re.search(r"如果你控制着传说牌，本牌的法力值消耗为（(\d+)）点", text):
        eff.cost_if_legendary = int(m.group(1))
    # 圣盾：给角色/随从套盾，英雄也吃得到（神圣佳酿）
    if "获得圣盾" in text:
        eff.divine_shield = True
        eff.scope = "target"
    # 误炸：三段随机伤害；「快枪」是本回合从牌库抽到时合并到一处（目标由玩家定）
    if "对随机随从分别造成" in text:
        nums = tuple(int(x) for x in re.findall(r"\$?(\d+)点", text)[:3])
        if getattr(card, "drawn_this_turn", False):
            eff.damage = sum(nums)
            eff.scope = "target"
            eff.note = "快枪：三段合并到同一目标"
        else:
            eff.random_damages = nums
            eff.scope = "random_enemies"
    # 警务光环：最左边随从 +2/+0 并获得吸血（持续回合不结算）
    if "你最左边的随从拥有" in text:
        eff.buff_atk = 2
        eff.grant_lifesteal = True
        eff.duration_turns = 3
        eff.scope = "friendly_leftmost"
    # 统一着装：变形为费用 +N 的随从并复制（变形由 apply_effect 结算）
    if "随机变形成为一个法力值消耗增加" in text:
        m = re.search(r"法力值消耗增加（(\d+)）点", text)
        eff.transform_bump = int(m.group(1)) if m else 1
        eff.scope = "target"
    # 电流导联：本回合下一个法术波及相邻随从（adjacent 由 apply_action 结算）
    if "还会以相邻的随从为目标" in text:
        eff.arms_adjacent = True
        eff.scope = "none"
    # 残骸遍野：伤害取决于本局残骸数，卡面读不到就按 0 兜底
    if "造成等同于你的残骸数量的伤害" in text and "随从" in text:
        eff.damage = getattr(card, "corpses", 0) or 0
        eff.scope = "target"
        eff.minion_only = True
    # 飞车劫掠：复制对手上回合用过的牌，按张数近似成抽牌（兜底 1 张）
    if "获取你的对手上回合使用的每张卡牌" in text:
        eff.draw = max(1, getattr(card, "opp_plays_last_turn", 0) or 0)
        eff.note = "按复制数近似抽牌"
    # 抉择分支的纯召唤句：整句锚避免误伤「随机召唤一个法力值消耗为（N）的随从」带前后文的牌
    m = re.fullmatch(r"随机召唤一个法力值消耗为（(\d+)）的随从。?", text)
    if m:
        eff.summon_n = 1
        eff.summon_cost = int(m.group(1))  # 结算走 summon_n 分支时要按这个费用抽卡
        eff.summon_costs = [int(m.group(1))]
        eff.known = True
    if m := _HEAL_RE.search(text):
        eff.heal = int(m.group(1))
    if not eff.damage and not eff.heal:
        if m := re.search(r"恢复(\d+)点", text):
            eff.heal = int(m.group(1))
    # 占位符身材的 buff（{0}/{0}）：不是定值，跳过，别让默认值污染全库抉择牌
    if (m := _BUFF_RE.search(text)) and "{0}" not in raw_text:
        eff.buff_atk, eff.buff_hp = int(m.group(1)), int(m.group(2))
    if "消灭所有" in text and "敌方随从" in text:
        # 「消灭所有攻击力小于或等于4的敌方随从」中间隔着条件，别当全场清场
        eff.destroy, eff.scope, eff.aoe = True, "enemy_minions", True
        eff.min_atk, eff.min_atk_op = _destroy_atk_condition(text)
    elif "消灭所有随从" in text:
        eff.destroy, eff.scope = True, "all_minions"
        eff.min_atk, eff.min_atk_op = _destroy_atk_condition(text)
    elif "消灭所有" in text and "随从" in text:
        # 「消灭所有攻击力大于或等于5的随从」这类带条件的群体消灭
        eff.destroy, eff.scope, eff.aoe = True, "all_minions", True
        eff.min_atk, eff.min_atk_op = _destroy_atk_condition(text)
    elif "消灭一个" in text and not eff.destroy_n:
        eff.destroy, eff.scope = True, "target"
        eff.min_atk, eff.min_atk_op = _destroy_atk_condition(text)
    # 方向丢了会把「小于3」当「杀大留小」，和卡面正好相反
    if eff.destroy and not eff.min_atk_op:
        eff.min_atk_op = ">="
    # 占位符张数的抽牌（{0}张牌）：跳过，避免把默认值当成固定抽 4 张
    if (m := _DRAW_RE.search(text)) and "{0}" not in raw_text:
        eff.draw = _num(m.group(1))
    if m := _SUMMON_RE.search(text):
        eff.summon_atk, eff.summon_hp = int(m.group(1)), int(m.group(2))
    if m := re.search(r"手牌中的随从牌获得\+(\d+)生命值", text):
        # 「使你手牌中的随从牌获得+N生命值」是整手牌都吃，不是只加第一张
        eff.buff_hand = True
        eff.buff_hand_all = True
        eff.buff_hp = max(eff.buff_hp, int(m.group(1)))
    if "为每个玩家召唤" in text:
        eff.summon_self, eff.summon_opp = True, True
        eff.summon_count = 2
        eff.summon_atk, eff.summon_hp = 2, 3
        if "变形" in text:
            # 变形：用「+1/+1」近似「变成费用+1的随从」
            eff.buff_atk = max(eff.buff_atk, 1)
            eff.buff_hp = max(eff.buff_hp, 1)
    # 梦境碎片：卡面就是一行属性加成（「+2/+2和扰魔」「+4生命值和嘲讽」）
    if (card.id or "").startswith("EDR_100t") or text.strip().startswith("+"):
        m2 = re.search(r"\+(\d+)/\+(\d+)", text)
        m3 = re.search(r"\+(\d+)攻击力", text)
        m4 = re.search(r"\+(\d+)生命值", text)
        if m2:
            eff.buff_atk, eff.buff_hp = int(m2.group(1)), int(m2.group(2))
        if m3:
            eff.buff_atk = max(eff.buff_atk, int(m3.group(1)))
        if m4:
            eff.buff_hp = max(eff.buff_hp, int(m4.group(1)))
        if eff.buff_atk or eff.buff_hp:
            eff.buff_hand = True          # 这类是给手牌/随从的加成
            eff.note = "梦境碎片"
    if "梦魇的恩赠" in text:
        eff.buff_atk, eff.buff_hp = max(eff.buff_atk, 2), max(eff.buff_hp, 2)
        eff.note = "梦境系列（随机之一，按 +2/+2 估）"
    # 攻击力文本：英雄加攻单独记（算进斩杀口径），其余算随从 buff。
    # 英雄那句也含「获得+N攻击力」，必须先判英雄，别让随从分支抢走。
    # 占位符加攻的 buff（强化/抉择牌）：跳过，避免默认值污染全库
    if "{0}" not in raw_text:
        if m := re.search(r"英雄获得\+(\d+)攻击力", text):
            eff.hero_atk_bonus = max(eff.hero_atk_bonus, int(m.group(1)))
        elif m := re.search(r"获得\+(\d+)攻击力", text):
            eff.buff_atk = max(eff.buff_atk, int(m.group(1)))
    # 「+1攻击力」这类只给攻击不给血的随从强化（强化 AV_661e2 一类附魔牌）
    if m := re.search(r"使其获得\+(\d+)攻击力", text):
        if "{0}" not in raw_text:
            eff.buff_atk = max(eff.buff_atk, int(m.group(1)))
        else:
            # 占位符强化：数值是选择时给的，给个最保守的 1 表示「有强化但不确定多少」
            eff.buff_atk = max(eff.buff_atk, 1)
    # 「使其获得+N生命值」（纯净藤蔓 TLC_813：条件分支——友方+2/敌方-2，
    # 引擎无法建模分支，按友方增益近似；敌方减血那半记 note）
    if m := re.search(r"使其获得\+(\d+)生命值", text):
        eff.buff_hp = max(eff.buff_hp, int(m.group(1)))
        if "-" in text:
            eff.note = "敌友条件分支（敌方为减血），按友方增益近似"
    if "偷取" in text and "手牌" in text:
        if m := re.search(r"偷取[^。]*?(\d+)\s*张手牌", text):
            eff.draw = max(eff.draw, int(m.group(1)))
            eff.opp_hand_delta = -int(m.group(1))
    if (m := re.search(r"随机召唤消耗总计\s*(\d+)\s*点法力值", text)):
        # 按 1 点法力 = 1/2 的身材折算：N 点 = N/2 个 2/4
        total = int(m.group(1))
        n = max(1, total // 2)
        eff.summon_count = n
        eff.summon_atk, eff.summon_hp = 2, 4
    if m := re.search(r"将所有随从的生命值变为(\d+)", text):
        eff.set_hp = int(m.group(1))
    # 「将一个随从的属性值变为N/M」（巨鳗面具）：引擎无「设为固定身材」字段，
    # 以 buff 近似（高估：无视原身材）；吸血/迫使攻击无法建模
    if m := re.search(r"将一个随从的属性值变为(\d+)/(\d+)", text):
        eff.buff_atk = max(eff.buff_atk, int(m.group(1)))
        eff.buff_hp = max(eff.buff_hp, int(m.group(2)))
        eff.note = "属性值变为固定身材（按buff近似）"
    # 「使所有随从变形成为N/M的…」（群体变形）：变形近似消灭（绵羊还留在对面场上，低估）
    if m := re.search(r"使所有随从变形成为(\d+)/(\d+)的", text):
        eff.destroy = True
        eff.scope = "all_minions"
        eff.aoe = True
        eff.note = "群体变形（近似全场消灭）"
    # 「召唤一个友方随从的一个复制」（辛艾萨莉地标）：地标不在 known 的类型兜底里，
    # 这里按召唤近似（复制的是已有的友方随从，身材不明，标 friendly 即可）
    if re.search(r"召唤一个友方随从的(一个)?复制", text):
        eff.summon_count = max(eff.summon_count, 1)
        eff.scope = "friendly"
    # 「使你牌库中所有法术牌的法力值消耗减少N点」（咒术洪流）：作用于牌库，按手牌减费近似
    if m := re.search(r"使你牌库中所有法术牌的法力值消耗减少（(\d+)）点", text):
        eff.cost_delta_self = -int(m.group(1))
    if "随机触发" in text and "亡语" in text:
        # 随机触发一个已死友方随从的亡语：具体效果无法预知，按「无收益」记录
        eff.known = True
        eff.note = "随机亡语（效果不计）"
        return eff
    if "拼装" in text:
        # 拼装：从卡池里取一张牌（等价于「发现/生成」这类资源）
        eff.discover = 1
    if "夺取" in text and "控制权" in text:
        eff.steal = True
    if "双倍" in text and "法力值消耗" in text:
        # 加成 = 本牌费用的两倍（费用在解析时已知）
        eff.buff_atk = eff.buff_hp = max(1, (card.cost or 0) * 2)
        if "手牌" in text:
            eff.buff_hand = True
    if "冻结" in text:
        eff.freeze = True
    # 随从的战吼伤害也算进去（例如「战吼：造成2点伤害」）
    if also := re.search(r"战吼[:：]?\s*造成(\d+)点伤害", text):
        eff.damage = max(eff.damage, int(also.group(1)))

    # 「兆示{0}。连击：造成N点伤害」：整句含占位符，通用伤害分支按守卫跳过；
    # 连击那半是真值，单独捞回来，别让整张牌落到未建模
    if (m := _COMBO_DAMAGE_RE.search(text)) and not eff.damage:
        eff.damage = int(m.group(1))

    # 表驱动补充：data/effects.json 里的规则优先于内置正则覆盖不到的写法
    extra = _pattern_effect(text, raw_text)
    if extra is not None:
        if extra.damage and not eff.damage:
            eff.damage, eff.aoe = extra.damage, extra.aoe
            # 内置规则给出的 scope 比表更准时不盖（如「超过目标生命值…命中敌方英雄」→enemy_hero）
            if not eff.scope or eff.scope == "target":
                eff.scope = extra.scope
        if extra.heal and not eff.heal:
            eff.heal = extra.heal
        if extra.draw and not eff.draw:
            eff.draw = _as_int(extra.draw)
        # 新字段从表规则同步到 eff（最早表里已有这些规则，但 copy 段没搬字段）
        for _name in ("divine_shield", "bonus_only", "random_damages", "grant_lifesteal",
                      "transform_bump", "arms_adjacent", "duration_turns"):
            _v = getattr(extra, _name, None)
            if _v and not getattr(eff, _name):
                setattr(eff, _name, _v)
        if extra.buff_atk and not eff.buff_atk:
            eff.buff_atk, eff.buff_hp = extra.buff_atk, extra.buff_hp
        if extra.buff_hp and not eff.buff_hp:
            # 只加血不加攻的规则（真言术：障）走不到上面那条
            eff.buff_hp = _as_int(extra.buff_hp)
        if extra.hero_atk_bonus and not eff.hero_atk_bonus:
            eff.hero_atk_bonus = _as_int(extra.hero_atk_bonus)
        if extra.destroy and not eff.destroy:
            eff.destroy, eff.scope, eff.aoe = True, extra.scope, extra.aoe
        if extra.summon_atk and not eff.summon_atk:
            eff.summon_atk, eff.summon_hp = extra.summon_atk, extra.summon_hp
        if extra.freeze:
            eff.freeze = True
        # 这几项以前漏拷了，规则进了表却一点作用都没有（21 条规则白写）：
        # 表里写了、这里不搬，等于静默丢弃
        if extra.mana and not eff.mana:
            eff.mana = _as_int(extra.mana)
        if extra.cost_delta_self and not eff.cost_delta_self:
            eff.cost_delta_self = _as_int(extra.cost_delta_self)
        if extra.cost_delta_opp and not eff.cost_delta_opp:
            eff.cost_delta_opp = _as_int(extra.cost_delta_opp)
        if extra.armor and not eff.armor:
            eff.armor = _as_int(extra.armor)
        if extra.discover and not eff.discover:
            # discover 是 int（1 张 / 2 张…），别压成 True 丢掉张数
            eff.discover = _as_int(extra.discover)
        if extra.discover_cost and not eff.discover_cost:
            eff.discover_cost = _as_int(extra.discover_cost)
        if extra.zhaoshi_tier and not eff.zhaoshi_tier:
            eff.zhaoshi_tier = bool(extra.zhaoshi_tier)
        if extra.summon_hp and not eff.summon_hp:
            eff.summon_hp = _as_int(extra.summon_hp)
        if extra.summon_n and not eff.summon_n:
            eff.summon_n = _as_int(extra.summon_n)
        if extra.summon_cost and not eff.summon_cost:
            eff.summon_cost = _as_int(extra.summon_cost)
        if extra.summon_cost_growth and not eff.summon_cost_growth:
            eff.summon_cost_growth = _as_int(extra.summon_cost_growth)
        if isinstance(extra.summon_costs, (list, tuple)) and not eff.summon_costs:
            # 表规则按 $n 替换后已是 int；防字符串混进数值字段
            eff.summon_costs = [_as_int(c) for c in extra.summon_costs]
        # 让对手召唤（脏鼠）：以前这条字段没搬，规则进了表却一点作用都没有
        if extra.summon_opp and not eff.summon_opp:
            eff.summon_opp = True
        # 表规则可能交出 "$1" 替换后的字符串，直接比 int 会在全库解析时炸
        _extra_sc = _as_int(extra.summon_count)
        if _extra_sc > eff.summon_count:
            eff.summon_count = _extra_sc
        if extra.steal:
            eff.steal = True
        if extra.set_hp and not eff.set_hp:
            eff.set_hp = _as_int(extra.set_hp)
        if getattr(extra, "minion_only", False):
            eff.minion_only = True
        if extra.min_atk and not eff.min_atk:
            eff.min_atk = _as_int(extra.min_atk)
            # 只拷门槛不拷方向会把「攻击力<=3」当成「>=3」，杀大留小
            if extra.min_atk_op:
                eff.min_atk_op = str(extra.min_atk_op)

    if re.search(r"获得\s*(?:一|1)?\s*个?\s*(?:空的)?\s*法力水晶", text):
        eff.mana = 1
    # 「复原N个法力水晶」= 本回合直接多 N 费（滋养/激活/青铜守护巨龙的精华一族）。
    # 「将一张可以复原两个法力水晶的饼干置入你的手牌」这类是生成手牌不是直接返费，
    # 直接给 mana 会把 2 费牌算成白送；生成物由表驱动按 draw 记
    if m := re.search(r"复原\s*([一二两三四五六七八九十]|\d+)\s*个?\s*法力水晶", text):
        if "置入" not in text or "手牌" not in text:
            token = m.group(1)
            n = int(token) if token.isdigit() else _CN_NUM.get(token, 0)
            eff.mana = max(eff.mana, n)
    # 「填满所有空的法力水晶」（充能）：上限 10 颗，本回合按填满近似
    if "填满所有空的法力水晶" in text:
        eff.mana = max(eff.mana, 10)
    if "发现" in text:
        eff.discover = 1
    # 护甲的写法很杂：「获得2点护甲」「+2护甲」「本回合+2护甲」
    if m := re.search(r"(\d+)\s*点?护甲", text):
        eff.armor = int(m.group(1))

    # 召唤：中文数字 + 数量 + 攻/血（「召唤两个1/1的僵尸」「召唤五个2/1的」）
    _cn = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}
    # 占位符身材的召唤（升级/抉择牌）：跳过内置正则，让表驱动按牌名给近似值
    if "{0}" not in raw_text:
        if m := re.search(r"召唤\s*(一|两|二|三|四|五|六|七|\d+)\s*[个只位]?\s*(\d+)\s*/\s*(\d+)", text):
            token = m.group(1)
            eff.summon_count = int(token) if token.isdigit() else _cn.get(token, 1)
            eff.summon_atk, eff.summon_hp = int(m.group(2)), int(m.group(3))
    if "{0}" not in raw_text and (m := re.search(r"复活为\s*(\d+)\s*/\s*(\d+)", text)):
        # 「将最多5份残骸复活为2/2」——按最多份数估
        cap = re.search(r"最多\s*(\d+)\s*份", text)
        eff.summon_count = min(int(cap.group(1)), 7) if cap else 1
        eff.summon_atk, eff.summon_hp = int(m.group(1)), int(m.group(2))
    # 表里写了明确数量就以表为准，放在内置正则之后：内置的「召唤一只5/5」
    # 会被卡面里引用的亡语文本带偏（死亡绽放），表里那条才是这张牌的召唤
    if extra is not None and _as_int(extra.summon_count) > 1:
        eff.summon_count = _as_int(extra.summon_count)
        if extra.summon_atk or extra.summon_hp:
            eff.summon_atk, eff.summon_hp = _as_int(extra.summon_atk), _as_int(extra.summon_hp)
    # 本回合加攻击力（盗贼/恶魔猎手英雄技能）
    if m := re.search(r"本回合\s*\+?\s*(?:\w\d+)?\s*(\d+)\s*攻击力", text):
        eff.buff_atk = int(m.group(1))

    # 「抽三张法力值消耗不同的牌」这类：抽 N 张后面还跟着限定语，
    # 原来的 抽N张牌 匹配不到，整张牌就被判成「效果未建模」
    if not eff.draw and "{0}" not in raw_text:
        if m := re.search(r"抽\s*(一|二|两|三|四|五|\d+)\s*张", text):
            token = m.group(1)
            eff.draw = int(token) if token.isdigit() else {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5}[token]
    if "回溯这张牌" in text:
        eff.known = True
        eff.note = "回溯：暂按无效果处理"
        return eff
    # 空效果 / 纯关键词占位：效果表写了 scope:none 就表示「这张牌本来就没动作」，
    # 不该再被「未建模」降权（维持时间线、回荡恐怖）
    if extra is not None and extra.scope == "none":
        eff.known = True
        # scope:none 是「本来就没动作」的标记，得真落到 eff 上，别留在 extra 里被丢掉
        eff.scope = "none"
        if not eff.note:
            eff.note = "空效果/未建模关键词（占位）"
        return eff
    # 「在你使用一张随从牌后，使其获得+X/+Y并使其休眠」：加成是延迟的，且目标会休眠，
    # 不能当成现在就到手的属性（否则这张牌会被严重高估）
    if "使用一张随从牌后" in text and "休眠" in text:
        # 加成不是现在到手，而是「下一个随从」吃到；同时那个随从会休眠一回合
        eff.pending_buff = max(eff.pending_buff, eff.buff_atk or 3)
        eff.buff_atk, eff.buff_hp = 0, 0
        eff.buff_hand = False
        eff.note = "下一个随从 +N/+N（会休眠一回合）"
    eff.known = bool(
        eff.damage or eff.heal or eff.draw or eff.buff_atk or eff.buff_hp
        or eff.hero_atk_bonus
        or eff.destroy or eff.summon_atk or eff.summon_hp
        # 表规则明确「召唤到己方场上 1 只」也算已知：这类牌的价值在召唤本身，token 身材写不写得出是另一回事
        # 判 extra 而非 eff：eff.scope 只在 damage/destroy 分支合并表值，且 summon_count 默认就是 1
        or (extra is not None and _as_int(extra.summon_count) >= 1 and extra.scope == "friendly")
        or eff.freeze or eff.mana or eff.armor
        or eff.cost_delta_self or eff.cost_delta_opp or eff.cost_if_legendary
        or eff.discover or eff.steal or eff.set_hp or eff.steal_hp_base
        or eff.destroy_n or eff.draw_n or eff.summon_n or eff.summon_costs
        or eff.divine_shield or eff.bonus_only or eff.random_damages
        or eff.grant_lifesteal or eff.transform_bump or eff.arms_adjacent
        or eff.minion_only  # 残骸遍野：伤害取决于残骸数，本局为 0 也算已建模
        or eff.buff_hand_all
    ) or card.type in ("MINION", "WEAPON", "HERO", "LOCATION")
    # 美味奶酪：召唤物费用随在手回合数成长，加在表规则给出的基础上
    if eff.summon_cost and eff.summon_cost_growth and card.turns_in_hand:
        eff.summon_cost += eff.summon_cost_growth * max(0, int(card.turns_in_hand))
    if not eff.known:
        eff.note = "效果未能建模"
    return eff


def is_passive_hero_power(card: "Card | None") -> bool:
    """被动英雄技能（文本以「被动」开头 / 含「被动」）不需要也不能主动使用。"""
    if card is None:
        return False
    import re as _re

    text = _re.sub(r"<[^>]+>", "", card.text or "")
    return "被动" in text[:40]


def hero_power_effect(card_class: str, card: "Card | None" = None) -> tuple[str, int, Effect]:
    """英雄技能（名称, 费用, 效果）。

    优先用**这张真实的英雄技能卡**解析出来的效果：现代炉石里同一职业会有
    升级版/替换版技能，写死的表必然对不上。表只作为拿不到卡时的兜底。
    """
    if card is not None and (card.text or ""):
        eff = parse_effect(card)
        return card.name, (card.cost if card.cost is not None else 2), eff
    table = {
        "MAGE": ("火焰冲击", 2, Effect(damage=1, scope="target")),
        "HUNTER": ("稳固射击", 2, Effect(damage=2, scope="enemy_hero")),
        "PRIEST": ("次级治疗术", 2, Effect(heal=2)),
        "WARRIOR": ("全副武装", 2, Effect()),
        "PALADIN": ("援军", 2, Effect(summon_atk=1, summon_hp=1)),
        "SHAMAN": ("图腾召唤", 2, Effect(summon_atk=0, summon_hp=2)),
        "ROGUE": ("匕首精通", 2, Effect()),
        "DRUID": ("变形", 2, Effect()),
        "WARLOCK": ("生命分流", 2, Effect(draw=1)),
        "DEMONHUNTER": ("恶魔之咬", 1, Effect()),
        "DEATHKNIGHT": ("召唤食尸鬼", 2, Effect(summon_atk=1, summon_hp=1)),
    }
    name, cost, eff = table.get(card_class, ("英雄技能", 2, Effect()))
    return name, cost, eff
