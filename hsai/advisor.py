"""把「真实日志状态 + 预判 + 建议」组装成一份给界面用的快照。

这一层是纯胶水，但它决定了整个工具好不好用：界面只读一个 JSON，
所有判断都带理由和置信度，缺数据时降级而不是报错。
"""

from __future__ import annotations

import dataclasses
import os
import re
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from . import cards as cards_mod
from . import decks as decks_mod
from . import effects_pending
from . import model as model_mod
from . import mulligan, policy, tag_rules
from . import review as review_mod
from .advisor_advice import AdvisorAdviceMixin
from .advisor_deck import AdvisorDeckMixin
from .cards import CardDB, windfury_attacks, cannot_attack_hero
from .infer import DeckPredictor, Prediction
from .meta import MetaDB
from .model import Board, SideState, Unit, deck_weights
from .paths import (
    CARD_POWER_JSON,
    LAST_REVIEW_JSON,
    META_DIR,
    MULLIGAN_WEIGHTS_JSON,
    POLICY_WEIGHTS_JSON,
    TAG_WEIGHTS_JSON,
)
from .state import GameState
from .tag_weights import Situation, explain, tag_weights

# 路径别名。被测试 mock.patch 的是 TAG_WEIGHTS_JSON / LAST_REVIEW_JSON / META_DIR
# （在 __init__ 与 _finish_game 里读），所以它们必须物理留在这个模块。
WEIGHTS_PATH = POLICY_WEIGHTS_JSON
MULLIGAN_WEIGHTS_PATH = MULLIGAN_WEIGHTS_JSON

from .advisor_board_helpers import (  # noqa: E402
    UNKNOWN,
    _attacks_left,
    _log_err,
    _still_dormant,
    _unit_from_view,
    _unknown_cards,
    _woke_this_turn,
)
from .advisor_config import _load_json, _positive_scale  # noqa: E402

_PASSIVE_RULE: dict[str, dict] = {}

def board_from_state(st: GameState) -> Board:
    ours, opp = st.sides()
    me = SideState(
        hero_hp=ours.health,
        armor=ours.armor,
        mana=ours.mana,
        max_mana=ours.max_mana,
        hero_class=ours.class_en or "NEUTRAL",
    )
    them = SideState(
        hero_hp=opp.health,
        armor=opp.armor,
        mana=opp.mana,
        max_mana=opp.max_mana,
        hero_class=opp.class_en or "NEUTRAL",
    )
    if st.cards:
        model_mod.set_card_db(st.cards)
        me.hand = []
        for v in ours.hand:
            card = st.cards.get(v.get("id") or "")
            if card is None:
                continue
            live = v.get("cost")
            if isinstance(live, int) and live != card.cost:
                card = dataclasses.replace(card, cost=live)   # 减费后的实付价
            turns = int(v.get("turns_in_hand") or 0)
            if turns:
                card = dataclasses.replace(card, turns_in_hand=turns)
            # 日志侧的状态字段补进 Card，parse_effect 才能按本局局势算伤害/抽牌
            extras = {}
            corpses = int(getattr(st, "corpses", 0) or 0)
            if corpses:
                extras["corpses"] = corpses
            opp_plays = int((getattr(st, "opp_plays", {}) or {}).get(st.turn - 1, 0) or 0)
            if opp_plays:
                extras["opp_plays_last_turn"] = opp_plays
            if v.get("drawn_this_turn"):
                extras["drawn_this_turn"] = True
            if extras:
                card = dataclasses.replace(card, **extras)
            me.hand.append(card)
        me.board = [_unit_from_view(v, st.cards) for v in ours.board]
        them.board = [_unit_from_view(v, st.cards) for v in opp.board]
    # 武器只在这里建一次：再建一遍会把耐久覆盖成 1，风怒也会丢
    if ours.weapon:
        w = ours.weapon
        wcard = st.cards.get(w.get("id") or "") if st.cards else None
        dur = max(1, int(w.get("durability") or w.get("health") or 1))
        w_max = int(w.get("max_attacks") or windfury_attacks(wcard))
        me.weapon = Unit(card_id=w.get("id") or "", name=w.get("name") or "武器",
                         atk=max(0, int(w.get("atk") or 0)),
                         hp=dur, max_hp=dur,
                         windfury=w_max >= 2, mega_windfury=w_max >= 4,
                         cannot_attack_hero=bool(w.get("cannot_attack_hero")) or cannot_attack_hero(wcard))
    # 攻击次数只放 hero_attacks_left（下面按英雄标签算）：斩杀估算也只认它，
    # 两个计数器都置位会让 apply_action 多打一次（和 sim/engine.py 同口径）
    # 帝国之眼在场：每回合 2 次技能，已用过的不能重复（进度来自日志）
    if any("帝国之眼" in (u.name or "") for u in me.board):
        me.cthun_uses_left = 2
        used = set(getattr(st, "cthun_used", set()) or set())
        me.cthun_used = used
        # 把全局进度也挂到当前这只克苏恩名下，legal_actions 才认「同一只不重复选」
        key = "default"
        for idx, u in enumerate(me.board):
            if u.name and u.name.startswith("克苏恩"):
                key = f"{u.card_id}#{idx}"
                break
        me._cthun_by_unit = {key: set(used)}

    # 被动英雄技能：记录计数器进度（例如「每使用五张随从牌」）
    hp_card = st.cards.get((ours.hero_power or {}).get("id") or "") if ours.hero_power else None
    if hp_card is None and st.cards is not None:
        # 视图缺失时从实体里找。注意：客户端会把被动技能挂到错误的一方
        # （实测萨满的「兹伊的力量」挂在了法师对手身上），所以按「职业归属」认，
        # 不按 controller。
        our_class = (ours.class_en or "").upper()
        same_class = []
        mine = []
        for _e in st.entities.values():
            _c = st.cards.get(getattr(_e, "card_id", "") or "")
            if _c is None or getattr(_c, "type", "") != "HERO_POWER":
                continue
            if our_class and (getattr(_c, "card_class", "") or "").upper() != our_class:
                continue
            same_class.append(_c)
            if getattr(_e, "controller", None) == st.our_id:
                mine.append(_c)
        # 同职业对战时无法靠职业区分，只能退回 controller
        if len(same_class) == 1:
            hp_card = same_class[0]
        elif mine:
            hp_card = mine[0]
    # 英雄技能视图有时会缺失（用掉/被替换），一旦认出规则就缓存住，别每帧重算
    cls_key = (ours.class_en or "").upper() or "?"
    if hp_card is not None and cls_key not in _PASSIVE_RULE:
        _PASSIVE_RULE[cls_key] = dict(policy.passive_rule(hp_card))
    rule = _PASSIVE_RULE.get(cls_key) or {}
    if rule:
        me.passive_rule = rule
        # 只数「从手牌打出的随从」，召唤物不算（和面板上的计数器同源）
        me.minions_played = int(getattr(st, "our_minions_played", 0) or 0)

    # 牌库内容我们看不到，但「还剩几张」影响摸牌与疲劳，用占位牌补齐。
    # 0 张（疲劳期）是合法值，不能拿 `or` 当「没数据」；只有 None 才回退到卡组张数。
    me.deck = _unknown_cards(ours.deck_count if ours.deck_count is not None
                             else st.deck_size)
    them.deck = _unknown_cards(opp.deck_count if opp.deck_count is not None
                               else st.deck_size)
    them.hand = _unknown_cards(opp.hand_count)
    hp_view = ours.hero_power or {}
    _hero = st.hero(st.our_id) if hasattr(st, "hero") else None
    if _hero is not None:
        # 英雄自己也可能有攻击力（没武器但被加过攻），日志里 ATK 标签就是它
        try:
            me.hero_atk = int(_hero.tags.get("ATK") or 0)
        except (TypeError, ValueError):
            me.hero_atk = 0
        # 风怒/超级风怒武器或光环下英雄能连打：按「总次数 − 已攻击」算
        _total = windfury_attacks(
            st.cards.get((ours.weapon or {}).get("id")) if st.cards else None)
        if _hero.tags.get("MEGA_WINDFURY"):
            _total = max(_total, 4)
        elif _hero.tags.get("WINDFURY"):
            _total = max(_total, 2)
        if me.weapon is not None:
            _total = max(_total, me.weapon.max_attacks)
        _used = int(_hero.tags.get("NUM_ATTACKS_THIS_TURN") or 0)
        me.hero_attacks_left = max(0, _total - _used)

    if hp_view.get("id") and st.cards:
        me.hero_power = st.cards.get(hp_view["id"])
        # 技能用过日志会给技能实体打 EXHAUSTED=1；拿不到就当没用（诚实降级：
        # legal_actions 仍生成技能动作，lethal_seq is None 的降级还能挡住虚报斩杀）
        me.hero_power_used = bool(hp_view.get("exhausted"))
    if opp.weapon:
        them.weapon = Unit(card_id=opp.weapon.get("id", ""), name=opp.weapon.get("name", "武器"),
                           atk=max(0, opp.weapon.get("atk") or 0), hp=1, max_hp=1)
    runes = getattr(st, "runes_played", {}) or {}
    me.blood_runes = int(runes.get("blood", 0) or 0)
    me.last_rune = dict(getattr(st, "last_rune", {}) or {})
    me.has_legendary_quest = bool(ours.as_dict().get("quests"))
    # 测试里的假 state 可能没有 opp_id，按 our_id 补，和 GameState 的取值一致
    opp_pid = getattr(st, "opp_id", 3 - st.our_id)
    bottles = getattr(st, "glowfly_bottle", {}) or {}
    me.glowfly_bottle = int(bottles.get(st.our_id, 0) or 0)
    them.glowfly_bottle = int(bottles.get(opp_pid, 0) or 0)
    leaf = getattr(st, "shadowleaf_bottle", {}) or {}
    me.shadowleaf_bottle = int(leaf.get(st.our_id, 0) or 0)
    them.shadowleaf_bottle = int(leaf.get(opp_pid, 0) or 0)
    zhaoshi = getattr(st, "zhaoshi", {}) or {}
    me.zhaoshi_count = int(zhaoshi.get("our", 0) or 0)
    them.zhaoshi_count = int(zhaoshi.get("opp", 0) or 0)
    board = Board([me, them], turn=max(1, st.turn), active=0 if st.effective_turn_owner() == st.our_id else 1,
                  cards=st.cards)
    return board


def _mulligan_hand(cards, hand_views: list[dict]) -> list:
    """起手牌全部来自卡组，只排除幸运币和不可收集的衍生牌。

    不用 cards.is_token：它按 id 后缀（t/t1）会把真卡误判成衍生物，
    实测 TIME_850t1 血斗士瓦莉拉因此从留牌窗里消失。
    """
    return [c for c in (cards.get(v.get("id") or "") for v in hand_views)
            if c and c.name != "幸运币" and getattr(c, "collectible", True)]


def _by_hand_order(hand: list[Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把留牌建议排成手牌从左到右的顺序。

    mulligan.advise 按分数降序返回（命令行和摘要要那个顺序），但四扇留牌小窗
    是一张牌一扇、横着排在它上面那张牌的正下方，顺序必须跟手牌一致。
    同名牌按 advise 里的先后配对；advise 少的牌宁可不画窗，也不编一条假结论。
    """
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        buckets.setdefault(row.get("id") or "", []).append(row)
    out: list[dict[str, Any]] = []
    for card in hand:
        bucket = buckets.get(card.id)
        if bucket:
            out.append(bucket.pop(0))
    return out


def _backfill_mulligan(mull: dict, hand_views: list[dict], cards) -> dict:
    """留牌建议那一帧手里有 entity_id→cardId，用它把起手快照里的空名字补上。"""
    by_eid = {v.get("entity_id"): v.get("id") for v in hand_views if v.get("id")}
    for key in ("hand", "kept"):
        for h in mull.get(key) or []:
            cid = h.get("id") or by_eid.get(h.get("eid"))
            if not cid:
                continue
            h["id"] = cid
            if not h.get("name"):
                c = cards.get(cid) if cards else None
                h["name"] = c.name if c is not None else cid
    return mull


def _fill_mulligan_from_advice(mull: dict, cards) -> None:
    """起手暗牌没有 cardId；建议里同一张牌已经解析出 id，缺几张补几张。"""
    hand = mull.get("hand") or []
    blanks = [h for h in hand if not h.get("id")]
    if not blanks:
        return
    known = {h.get("id") for h in hand if h.get("id")}
    spare = [a for a in (mull.get("advice") or [])
             if a.get("id") and a.get("id") not in known]
    if len(spare) != len(blanks):
        return
    for h, a in zip(blanks, spare):
        h["id"] = a["id"]
        h["name"] = a.get("name") or (
            cards.get(a["id"]).name if cards and cards.get(a["id"]) else a["id"])


_COIN_NAMES = frozenset({"幸运币", "The Coin"})


def _board_snapshot(board: Board, cards: CardDB | None) -> dict[str, Any]:
    """复盘用的当下场面快照：只留随从关键字段，逐回合写进 games.jsonl。"""

    def unit_view(u: Unit) -> dict[str, Any]:
        card = cards.get(u.card_id) if (cards and u.card_id) else None
        v = {"name": u.name, "atk": u.atk, "hp": u.hp, "card_id": u.card_id,
             "cost": card.cost if card is not None else 0}
        for key in ("taunt", "divine", "lifesteal", "windfury", "rush", "dormant"):
            if getattr(u, key, False):
                v[key] = True
        return v

    def weapon_view(w: Unit | None) -> dict[str, Any] | None:
        return {"name": w.name, "atk": w.atk, "durability": w.hp} if w is not None else None

    views = []
    for side in board.sides:
        live = [u for u in side.board if getattr(u, "alive", True)]
        views.append(([unit_view(u) for u in live], weapon_view(side.weapon),
                      sum(u.atk for u in live)))
    return {"our": views[0][0], "opp": views[1][0],
            "our_weapon": views[0][1], "opp_weapon": views[1][1],
            "our_atk": views[0][2], "opp_atk": views[1][2]}


def _turn_as_dict(rec: Any) -> dict[str, Any]:
    """没有场面快照的旧回合不写 board 键，免得复盘里多一个空的 None。"""
    snap = getattr(rec, "board", None)
    d = asdict(rec)
    if snap is None:
        d.pop("board", None)
    else:
        d["board"] = snap
    return d


def _count_playable(hand, mana: int, cards_ref=None) -> int:
    """能打的牌数。幸运币只是换法力、纯减费法术只是给下一张铺路：都不算法力够就能打的牌。"""
    from .model import parse_effect
    n = 0
    for h in hand:
        if (h.get("cost") or 0) > mana or h.get("name") in _COIN_NAMES:
            continue
        card = cards_ref.by_name_or_id(str(h.get("name") or "")) if cards_ref is not None else None
        if card is not None and card.is_spell:
            eff = parse_effect(card)
            if eff.is_empty() and (eff.cost_delta_self or eff.cost_delta_opp):
                continue
        n += 1
    return n


def _class_from_seen(st, cards) -> str:
    """英雄皮肤和技能都可能晚到；用「已经看到的我方牌」按职业投票兜底。"""
    seen = (list(getattr(st, "our_hand_ids", []) or [])
            + list(getattr(st, "our_played", []) or [])
            + list(getattr(st, "our_deck_ids", []) or []))
    votes: Counter = Counter()
    for cid in seen:
        c = cards.get(cid) if cards else None
        if c is not None and c.card_class and c.card_class != "NEUTRAL":
            votes[c.card_class] += 1
    return votes.most_common(1)[0][0] if votes else ""


def _turn_extras(st: GameState, advice: dict[str, Any]) -> dict[str, Any]:
    """TurnRecord 里「本回合做了什么」那几项，建记录和刷新时共用。"""
    turn = st.turn
    return {
        "actions": list(getattr(st, "turn_actions", {}).get(turn, [])),
        "opp_actions": [str(f.get("name") or "") for f in getattr(st, "feed", [])
                        # 对手出牌发生在自己的回合（我方回合号 -1），按回合号相等
                        # 抓永远是空的；顺带收本回合内对手打出的（奥秘等）
                        if f.get("who") == "opp" and f.get("turn") in (turn, turn - 1)],
        "advice_detail": [str((ln or {}).get("title") or "")
                          for ln in (advice.get("lines") or [])[:3]],
        "discovers": [dict(c) for c in getattr(st, "choice_picks", []) if c.get("turn") == turn],
        "hero_targets": list(getattr(st, "turn_hero_targets", {}).get(turn, [])),
    }


class Advisor(AdvisorDeckMixin, AdvisorAdviceMixin):
    def __init__(self, cards: CardDB | None = None, *, meta_path: Path = META_DIR) -> None:
        self.cards = cards if cards is not None else cards_mod.load()
        self.meta = MetaDB.load(self.cards, meta_path)
        self.predictor = DeckPredictor(self.meta, self.cards)
        self.policy_weights = _load_json(WEIGHTS_PATH).get("weights", {})
        # 卡组乘数在基础权重上叠；_reload_deck 每次重算，但基线不能跟着滚。
        self._base_weights = dict(self.policy_weights)
        self.deck_plan: dict = {}
        self.mulligan_weights = _load_json(MULLIGAN_WEIGHTS_PATH).get("weights", {})
        # 动态标签权重的覆盖配置：手写文件，坏形状（weight 不是 dict）跟坏 JSON 一样按没配处理
        tag_cfg = _load_json(TAG_WEIGHTS_JSON)
        raw_tag_weights = tag_cfg.get("weights")
        self.tag_weight_overrides: dict[str, float] = (
            raw_tag_weights if isinstance(raw_tag_weights, dict) else {})
        # 缩放系数同样来自这份配置；坏值回退到各模块自己的常量
        self.tag_mulligan_scale = _positive_scale(
            tag_cfg.get("mulligan_scale"), mulligan.MULLIGAN_SCALE)
        self.tag_play_scale = _positive_scale(
            tag_cfg.get("play_scale"), policy.TAG_WEIGHT_SCALE)
        # 单卡分强度：单独配置，缺/坏文件走默认值（默认开启）。
        from .card_score import DEFAULT_CARD_POWER_SCALE
        cp_cfg = _load_json(CARD_POWER_JSON)
        cp_weights = cp_cfg.get("weights")
        cp_weights = cp_weights if isinstance(cp_weights, dict) else {}
        self.card_power_scale = _positive_scale(
            cp_weights.get("card_power_scale"), DEFAULT_CARD_POWER_SCALE)
        self._deck_game_ts = ""
        self._deck_state: GameState | None = None
        self._reload_deck()
        self._recorded = False
        self._mulligan_shown = False
        self._mulligan_advice: dict[str, Any] | None = None
        # 第一帧的留牌建议：局末复盘要用「当时的建议」对照实际保留，不能被清掉
        self._mulligan_saved: dict[str, Any] | None = None
        self._turn_rec: review_mod.TurnRecord | None = None
        self._last_advice: dict[str, Any] | None = None
        self._game_turns: list[dict] = []
        self.last_findings: list[str] = []
        self._issues: list[str] = []
        # 待补清单的落点。测试把它改道到临时目录，所以必须走属性而不是模块常量
        self.pending_path: Path = effects_pending.PENDING_PATH
        self._unknown_turn_seen: set[int] = set()

    def snapshot(self, st: GameState) -> dict[str, Any]:
        # 新局判定跟 ui._update 同源：watcher 每局换对象，回放里靠 _create_ts 变化。
        # 卡组只在局首重读，局内冻结，免得半局换牌库。
        game_ts = str(getattr(st, "_create_ts", "") or "")
        prev_ts = self._deck_game_ts
        new_game = self._deck_state is not None and (
            self._deck_state is not st or game_ts != prev_ts)
        if self._deck_state is None:
            # 首帧只认基线：__init__ 已经读过，别覆盖调用方刚设的卡组字段。
            # 清空要在 board_from_state 之前，否则上一局的英雄技能规则会串到新局
            _PASSIVE_RULE.clear()
        elif new_game:
            _PASSIVE_RULE.clear()
            self._reload_deck()
        self._deck_state = st
        self._deck_game_ts = game_ts
        # 换了局：把「这一局只记一次」的开关和上一局的记录清掉。不能等看见了 game_over
        # 才清 —— 日志半途接入时上一局的结束永远不会出现，_recorded 一直是假，
        # 上一局的回合记录和留牌开关就会串进下一局（ui._update 已经这么干了）。
        # 新状态自己已是 game_over、_create_ts 又没变时除外：那是同一局被重放
        # （日志重建 / 回放循环），清掉会让同一局再记一遍，还会擦掉刚出的复盘。
        if new_game and not (st.game_over and game_ts == prev_ts):
            self._recorded = False
            self._mulligan_shown = False
            self._mulligan_advice = None
            self._turn_rec = None
            self._last_advice = None
            self._game_turns = []
            self.last_findings = []
            self._issues = []
            self._unknown_turn_seen = set()
        # 卡组张数优先用登记过的（40 张卡组也能算对）。同步给状态层：
        # 抽牌计数的物理上限和这里的牌库反推必须是同一个数。
        deck_total = len(self.our_deck) or 30
        st.deck_size = deck_total
        ours, opp = st.sides()
        pred = self._predict(st, opp)

        # 动态标签权重（DYNAMIC-WEIGHTS.md §3）：先按当前局势算一份，留牌/出牌各取所需。
        # 结算/未开局阶段没有「本回合」可言，按留牌口径（只看职业对位）降级。
        board = board_from_state(st)
        own_phase = "mulligan" if st.phase == "mulligan" else "playing"
        situation = self._situation(st, pred, board, phase=own_phase)
        tag_weight_table = tag_weights(situation, self.tag_weight_overrides)

        # 牌库张数：state 层按初始牌库实体计数给出真实读数，这里不再重算。
        # AI 解释层（build_prompt）一直读 snap["quest"]，快照却从没写过它，
        # 任务信息因此进不了复盘。取我方仍在 SECRET 区的第一个任务；
        # 进度读不到就别塞 None，让展示层降级成「?」。
        our_view = ours.as_dict()
        # 日志没有可靠的「技能已用」信号，取引擎同源的布尔降级值，别让读取方拿到 None
        our_view["hero_power_used"] = board.sides[0].hero_power_used
        quest_now = (our_view.get("quests") or [{}])[0]
        quest = {"name": quest_now.get("name") or ""}
        if quest_now.get("progress") is not None:
            quest["progress"] = quest_now["progress"]
        if quest_now.get("total") is not None:
            quest["total"] = quest_now["total"]
        snap: dict[str, Any] = {
            "type": "snapshot",
            "ts": datetime.now().strftime("%H:%M:%S"),
            "phase": st.phase,
            "turn": st.turn,
            "is_our_turn": st.effective_turn_owner() == st.our_id,
            "turn_known": st.effective_turn_owner() in (1, 2),
            # 结束回合阶段比回合归属切换早到：界面要立刻撤掉上一回合的建议
            "end_turn_seq": st.end_turn_seq,
            "turn_ending": st.turn_ending and st.phase == "playing",
            "our": our_view,
            "opp": opp.as_dict(),
            "two_cost_played": int(getattr(st, "two_cost_played", 0)),
            "quest": quest,
            "prediction": self._prediction_dict(pred),
            "feed": list(st.feed)[-10:],
            "choice": self._choice_view(st),
            "cthun": st.cthun_view(),
            # 这一回合我方实际做了什么（出牌 / 攻击），局后对照建议用
            "actions": list(getattr(st, "turn_actions", {}).get(st.turn, [])),
            # 被动英雄技能的计数器（如「每使用五张随从牌」）
            "passive": {"name": (ours.hero_power or {}).get("name") or "",
                        "played": int(getattr(st, "our_minions_played", 0) or 0),
                        "every": int((policy.passive_rule(
                            self.cards.get((ours.hero_power or {}).get("id") or "")) or {}).get("every") or 0)},

            "unmodelled": list(getattr(st, "unmodelled", [])),
            "opp_played": [st._name(c) for c in list(st.revealed_opp_order)[-12:] if c],
        }

        if snap.get("our"):
            # deck_count 已是实体计数的真实读数（起手 3/4 张已计入），
            # 不再用「卡组张数 − 已抽到」覆盖它
            snap["our"]["deck_count"] = ours.deck_count

        # 有些客户端在留牌阶段不给我方手牌的 cardId，等它揭示出来时已经进入对局了。
        # 所以兜底：第一回合开始、还没出牌、手牌 >=3 张时，补一次留牌建议。
        need_fallback = (
            st.phase == "playing"
            and st.turn <= 2
            and not self._mulligan_shown
            and len(ours.hand) >= 3
        )
        if (st.phase == "mulligan" or need_fallback) and ours.hand:
            hand = _mulligan_hand(self.cards, ours.hand)
            # 客户端留牌阶段常不给 cardId，这里解析出来是空的；别用空手牌算出一份
            # 空建议后把 _mulligan_shown 置真，否则进对局后 need_fallback 永远不再补算
            if hand:
                # SendChoices 时部分起手牌还没 cardId，收局补不到；趁这帧手牌视图有 eid 先补名字
                st.mulligan = _backfill_mulligan(getattr(st, "mulligan", {}) or {}, ours.hand, self.cards)
                # 起手没场面，留牌阶段要忽略局面信号；对局内补的那次留牌同理。
                mulligan_situation = situation if own_phase == "mulligan" else dataclasses.replace(
                    situation, phase="mulligan")
                self._mulligan_advice = {
                    "advice": _by_hand_order(hand, mulligan.advise(
                        hand,
                        cards=self.cards,
                        prediction=pred,
                        our_tags=self.our_tags,
                        is_first=st.our_id == 1,
                        weights=self.mulligan_weights,
                        opp_class=opp.class_en or "",
                        situation=mulligan_situation,
                        tag_weight_overrides=self.tag_weight_overrides,
                        tag_scale=self.tag_mulligan_scale,
                        card_power_scale=self.card_power_scale,
                    )),
                }
                self._mulligan_shown = True
                if self._mulligan_saved is None:
                    self._mulligan_saved = self._mulligan_advice
        # 兜底那次只算一帧，但留牌窗要一直挂到起手回合结束——缓存住每帧回填，
        # 否则建议闪一下就没、窗口跟着缩回去。过了起手回合就清掉，别挡着选牌位。
        early = st.phase == "mulligan" or (st.phase == "playing" and st.turn <= 2)
        if early and self._mulligan_advice:
            snap["mulligan"] = self._mulligan_advice
        elif not early:
            self._mulligan_advice = None

        self._ensure_deck(st)
        # 自动选中的牌是这帧才认出来的，牌库上限要跟着补一次，别停在 30
        if self.our_deck and st.deck_size != len(self.our_deck):
            st.deck_size = len(self.our_deck)
        deck_ctx = self._deck_context(st)
        if deck_ctx:
            # 标题张数服从「对战信息」的真实读数：实体计数含洗回牌库的牌，
            # 明细仍按「卡组 − 手牌 − 已打出」推算，两者口径不同时以读数为准
            deck_ctx["left"] = snap["our"]["deck_count"]
        snap["deck"] = deck_ctx
        if st.phase == "playing":
            if opp.health > 0:
                snap["advice"] = self._advice(
                    st, pred, board=board, tag_weights=tag_weight_table,
                    tag_scale=self.tag_play_scale)
                self._last_advice = snap["advice"]
            else:
                # 伤害已经结算完、PLAYSTATE 还没到的那一帧：对面已经死了，
                # 再算一遍只会把斩杀提示换成废话。
                snap["advice"] = self._last_advice or {
                    "lethal": False, "lethal_damage": 0, "lines": []}
        elif st.phase == "game_over":
            # 结算帧同理：留最后一帧的建议，窗口收起前看到的就是刚才那手。
            snap["advice"] = self._last_advice or {
                "lethal": False, "lethal_damage": 0, "lines": []}
        else:
            snap["advice"] = {"lethal": False, "lethal_damage": 0, "lines": []}

        # 能斩杀时权重要「斩杀置顶」；plan_turn 已先按斩杀路线算过，这里只为把
        # 同一套权重和解释暴露给界面，不改已经算出来的路线。
        if snap["advice"].get("lethal") and not situation.lethal:
            situation = dataclasses.replace(situation, lethal=True)
            tag_weight_table = tag_weights(situation, self.tag_weight_overrides)
        snap["tag_weights"] = {
            "weights": tag_weight_table,
            "reasons": explain(situation),
            "mulligan_scale": self.tag_mulligan_scale,
            "play_scale": self.tag_play_scale,
        }

        snap["advice"]["defense"] = self._defense(st, pred, snap)
        snap["warning"] = self._warning(st, pred, snap["advice"])
        self._track_turn(st, snap['advice'], pred)
        # 胜负单独给一个字段：AI 复盘写教训、案例入库都要用它。
        # 以前 ui 里靠 `"win" if (... and False)` 占位，导致这两处的 result 永远是空串。
        snap["result"] = ("win" if st.winner == st.our_id else "loss") if st.game_over else ""
        if st.game_over and not self._recorded:
            won = st.winner == st.our_id
            # 复盘线程要报「记了几个我方回合」，_finish_game 会清空 _game_turns，先留在 snap 里
            snap["our_turns"] = len(self._game_turns)
            self._record_result(st, pred)
            try:
                self._finish_game(st, won)
            except Exception as exc:      # 之前这里静默吞掉，导致复盘不更新却毫无线索
                _log_err(f"finish_game 失败：{type(exc).__name__}: {exc}")
            self._recorded = True
        self._collect_issues(st, snap)
        if st.game_over:
            # 每一帧都给，别只在第一次 game_over 时给（否则窗口二次渲染就丢了）
            snap["review"] = list(getattr(self, "last_findings", []))
            snap["issues"] = list(self._issues)
        return snap

