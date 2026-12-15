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


class Advisor:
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

    def _reload_deck(self) -> None:
        """每局开始重读卡组：两局之间用户可能改过牌，局内冻结不重读。"""
        # 只读不写：Decks.log 落盘在 UI 启动线程里做，new Advisor 不许有副作用
        self.saved_decks = decks_mod.load_all(self.cards)
        self.our_deck: list[str] = []
        self.our_deck_name: str = ""
        self.our_class_cn: str = ""
        self.our_tags: list[str] = []
        self.our_archetype: str = ""
        self.deck_summary: str = ""
        self.deck_plan: dict = {}
        self.policy_weights = dict(self._base_weights)
        self._auto_deck: decks_mod.SavedDeck | None = None
        self._deck_manual = False
        # 预选的那套只是拿来显示，局首还要让 queued 有机会顶掉它
        self._deck_preselected = False
        mines = [d for d in self.saved_decks if d.source == "mine"]
        if len(self.saved_decks) == 1 or len(mines) == 1:
            # 开局前窗口也要有东西显示：只有一套（或只手录了一套）就直接认
            self._apply_deck(mines[0] if len(mines) == 1 else self.saved_decks[0])
            self._deck_preselected = True

    def _apply_deck(self, deck: decks_mod.SavedDeck) -> None:
        """选中一套牌：卡表、概要、标签、计划、卡组乘数一起换，别让界面各说各话。"""
        self._auto_deck = deck
        self.our_deck = [cid for cid, n in deck.cards.items() for _ in range(n)]
        self.our_deck_name = deck.name
        self.our_class_cn = deck.class_cn
        self.our_tags = list(deck.tags)
        self.our_archetype = deck.archetype
        self.deck_summary = deck.summary
        self.deck_plan = deck.plan if isinstance(deck.plan, dict) else {}
        self.policy_weights = deck_weights(self.our_deck, self.cards, self._base_weights)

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

    def _situation(self, st: GameState, pred: Prediction, board: Board, *,
                   phase: str, lethal: bool = False) -> Situation:
        """当前局面 → 权重层的 Situation（DYNAMIC-WEIGHTS.md §2）。

        数字全部来自 board_from_state 的 SideState 和 st.sides() 的展示视图；
        读到什么就传什么，缺的字段留给 dataclass 默认值，不猜。
        """
        ours, opp = st.sides()
        me, them = board.sides[0], board.sides[1]
        style = frozenset(pred.candidates[0].tags) if pred.candidates else frozenset()
        return Situation(
            our_class=ours.class_en or "",
            opp_class=opp.class_en or "",
            our_archetype=self.our_deck_name or self.our_archetype,
            opp_archetype=pred.name,
            opp_style=style,
            our_tags=frozenset(self.our_tags),
            our_hp=me.hero_hp,
            our_armor=me.armor,
            opp_hp=them.hero_hp,
            opp_armor=them.armor,
            our_board_attack=me.board_attack,
            opp_board_attack=them.board_attack,
            our_board_count=len(me.board),
            opp_board_count=len(them.board),
            our_hand_count=len(me.hand),
            opp_hand_count=len(them.hand),
            our_mana=me.mana,
            turn=max(1, st.turn),
            aoe_risk=float(pred.aoe_risk or 0.0),
            removal_risk=float(pred.removal_risk or 0.0),
            lethal=lethal,
            phase=phase,
        )

    def _collect_issues(self, st: GameState, snap: dict[str, Any]) -> None:
        """记下本局「识别失败」的地方，结束时会告诉用户。"""
        if (not snap.get("turn_known")) and st.turn >= 1 and st.turn not in self._unknown_turn_seen:
            self._unknown_turn_seen.add(st.turn)
            self._issues.append(f"第 {st.turn} 回合：没能判定该谁行动")
        for name in getattr(st, "unmodelled", [])[:5]:
            item = f"卡牌效果未建模：{name}"
            if item not in self._issues:
                self._issues.append(item)


    def _predict(self, st: GameState, opp) -> Prediction:
        # 只看「卡组自带的牌」：衍生物（复活的食尸鬼、骷髅这类）不代表卡组形态
        observed = [(cid, st.revealed_turns.get(cid))
                    for cid in st.revealed_opp_order
                    if cid and not self.cards.is_token(cid)]
        cls = opp.class_en or "UNKNOWN"
        pred = self.predictor.predict(
            cls,
            observed,
            turn=st.turn,
            hand_count=opp.hand_count,
            deck_count=opp.deck_count if opp.deck_count is not None else max(1, st.deck_size - st.turn),
            opp_mana=opp.max_mana,
        )
        return pred

    def _prediction_dict(self, pred: Prediction) -> dict[str, Any]:
        d = pred.as_dict()
        return d

    def _advice(self, st: GameState, pred: Prediction, *, board: Board | None = None,
                tag_weights: dict[str, float] | None = None,
                tag_scale: float | None = None) -> dict[str, Any]:
        if not self.cards:
            return {"lethal": False, "lethal_damage": 0, "lines": []}
        board = board if board is not None else board_from_state(st)
        if tag_scale is None:
            tag_scale = self.tag_play_scale
        # 用推断出来的回合归属：turn_owner 在日志里常常是 None，
        # 直接比较会让引擎永远以为「对手回合」，从而不给任何出牌建议
        # 日志里的 TURN 标签最权威；拿不到时才用推断值。
        # 只要不是我们的回合，就一个字都不给。
        _owner = st.turn_owner if st.turn_owner in (1, 2) else st.effective_turn_owner()
        turn_owner_ours = _owner == st.our_id
        if not turn_owner_ours:
            # 对手回合不给出牌建议：他的场面马上会被改掉，这时候的建议没意义。
            # 对手刚打了什么，看「对战信息」里的对手预判一行。
            return {"lethal": False, "lethal_damage": 0, "lines": []}

        result = policy.plan_turn(
            board,
            self.cards,
            aoe_risk=pred.aoe_risk,
            weights=self.policy_weights,
            side=0,
            tag_weights=tag_weights,
            tag_scale=tag_scale,
            card_power_scale=self.card_power_scale,
            plan=self.deck_plan,
        )
        lethal = result["lethal"]
        lines = policy.advice_lines(result)

        # 复活类牌：手牌里有「复活」字样时，告诉最值得复活的是谁
        grave = [g for g in (st.sides()[0].graveyard or []) if (g.get("atk") or 0) + (g.get("hp") or 0) > 0]
        revive_cards = [c for c in board.sides[0].hand
                        if c is not None and "复活" in (c.text or "")]
        if grave and revive_cards:
            best = max(grave, key=lambda g: (g.get("cost") or 0) * 2
                       + (g.get("atk") or 0) + (g.get("hp") or 0))
            lines.insert(0, {
                "title": f"复活 {best.get('name')} 最划算",
                "detail": (f"墓地里 {len(grave)} 只可选，它 {best.get('atk')}/{best.get('hp')}，"
                           f"{best.get('cost')} 费"),
            })

        return {
            "lethal": bool(lethal["lethal"]),
            "lethal_damage": int(lethal["damage"]),
            "lines": lines,
            "board_snapshot": _board_snapshot(board, self.cards),
        }

    def _ensure_deck(self, st: GameState) -> None:
        """没有手动登记卡组时，从 Decks.log + 已经看到的牌自动认出这局用的是哪套。"""
        if self._deck_manual or (self._auto_deck is not None and not self._deck_preselected):
            return
        if not self.saved_decks:
            return
        our_class = st.sides()[0].class_en or ""
        # 优先用「点开始对战时客户端写下的那套牌」——这是直接读到的，不是猜的
        queued = decks_mod.load_queued(self.cards)
        q = decks_mod.pick_queued(queued, getattr(st, "create_ts", ""))
        if q is not None and (not our_class or q.class_en == our_class):
            # queued 来自客户端，没有手写字段；先在候选里找同一套，别把概要/计划丢了
            for d in self.saved_decks:
                if q.deck_id and q.deck_id == d.deck_id:
                    self._apply_deck(d)
                    self._deck_preselected = False
                    return
                if q.code and q.code == d.code:
                    self._apply_deck(d)
                    self._deck_preselected = False
                    return
                if q.cards and dict(q.cards) == dict(d.cards):
                    self._apply_deck(d)
                    self._deck_preselected = False
                    return
            self._apply_deck(q)
            self._deck_preselected = False
            return
        seen = list(st.our_hand_ids) + list(st.our_played) + list(st.our_deck_ids)
        deck, score = decks_mod.best_match(self.saved_decks, seen, our_class, self.cards)
        if deck is None:
            return
        # 要求「看到的牌有 60% 命中」，不能因为同职业只有一套就无条件认
        if score >= 0.6:
            self._apply_deck(deck)
            self._deck_preselected = False

    def _deck_context(self, st: GameState) -> dict[str, Any]:
        """我方卡组还剩什么 —— 建议要「知道自己有什么牌」才谈得上取舍。"""
        if not self.cards:
            return {}
        if self._auto_deck is not None and not self._deck_manual:
            total = Counter(self._auto_deck.cards)
            name = self._auto_deck.name
            class_cn = self._auto_deck.class_cn
            source = self._auto_deck.source or "auto"
        else:
            if not self.our_deck:
                return {}
            total = Counter(self.our_deck)
            name = self.our_deck_name or "我的卡组"
            class_cn = self.our_class_cn
            source = "manual"
        # 优先用状态层按「离开牌库的区域变化」逐张记的口径：our_hand_ids 去重，
        # 抽到又打出的牌会被旧口径扣两次，起手换回的牌也没减，都会让明细偏少。
        left_deck = getattr(st, "our_left_deck", None)
        used = left_deck if left_deck is not None else (
            Counter(st.our_hand_ids) + Counter(st.our_played))
        remaining = total - used
        left = sum(max(0, n) for n in remaining.values())
        cards = []
        for cid, n in remaining.items():
            if n <= 0:
                continue
            c = self.cards.get(cid)
            if c is None:
                continue
            # 功能标签按卡面现算：读缓存可能还没 build 过会静默变空；
            # 「未知」是规则拿不准的内部标记，不摆给玩家看
            func_tags = [t for t in tag_rules.TAG_ORDER
                         if t != "未知" and tag_rules.RULES[t](c)]
            cards.append({"id": cid, "name": c.name, "cost": c.cost,
                          "count": n, "type_cn": c.type_cn, "func_tags": func_tags,
                          "rarity": c.rarity})
        # 关键牌 = 剩下的高费牌（通常是赢点）
        cards.sort(key=lambda x: (-x["cost"], x["name"]))
        key = [c for c in cards if c["cost"] >= 5][:3] or cards[:2]
        out: dict[str, Any] = {
            "name": name,
            "class_cn": class_cn,
            "left": left,
            "cards": cards,
            "key_cards": key,
            "source": source,
        }
        # 只有配了概要才给这个键，老快照形状不变
        summary = getattr(self, "deck_summary", "")
        if summary:
            out["summary"] = summary
        return out

    def _choice_view(self, st: GameState) -> dict[str, Any] | None:
        ch = getattr(st, "choice", None)
        if not ch or not ch.get("options"):
            return None
        try:
            st.note_cthun_choice([o.get("name") for o in ch["options"]])
        except Exception as exc:
            _log_err(f"记录克苏恩抉择失败：{type(exc).__name__}: {exc}")
        opts = []
        for o in ch["options"][:6]:
            card = self.cards.get(o.get("id")) if o.get("id") else None
            raw = (card.text if card else "") or ""
            opts.append({"name": o.get("name") or (card.name if card else "?"),
                         "cost": card.cost if card else None,
                         "text": re.sub(r"<[^>]+>", "", raw).replace("$", "")})
        # 克苏恩技能的选择里会混进打出的那张源牌，只保留技能项
        skills = ("克苏恩的愤怒", "克苏恩的领域", "克苏恩的凝视", "克苏恩的仆从")
        only_skills = [o for o in opts if o.get("name") in skills]
        if len(only_skills) >= 2:
            opts = only_skills
        return {"type": ch.get("type"), "min": ch.get("min"), "max": ch.get("max"), "options": opts}

    def _threat_names(self, pred: Prediction, mana: int, test, limit: int = 2) -> str:
        """从对手还没揭示的牌里挑几张符合威胁、现在打得出的，按期望张数排。

        只报概率玩家没法防；报出「可能是哪几张」才知道该防什么。费用打不出来的
        不列——对手这回合用不了，列出来只会制造恐慌。
        """
        ranked = []
        for cid, copies in (getattr(pred, "remaining", None) or {}).items():
            card = self.cards.get(cid)
            if card is None or (card.cost or 0) > mana:
                continue
            if test(card):
                ranked.append((copies, card.name))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        names = [name for _, name in ranked[:limit]]
        return f"（可能：{'、'.join(names)}）" if names else ""

    def _defense(self, st: GameState, pred: Prediction, snap: dict[str, Any]) -> list[str]:
        """「怎么防对面的针对牌」：把威胁翻译成具体动作，而不是只报概率。"""
        out: list[str] = []
        if st is not None:
            opp_r = getattr(st, "opp_runes_played", {}) or {}
            opp_blood = int(opp_r.get("blood", 0) or 0)
            opp_class = (st.sides()[1].class_en or "").upper()
            ours, _ = st.sides()
            # 场面视图可能是 dict（真实快照）或 Unit（测试/模拟），血量按两种取法兼容
            board_hps = [(u.get("hp") if isinstance(u, dict) else getattr(u, "hp", 0)) or 0
                         for u in ours.board]
            low_hp = min([ours.health + ours.armor] + [h for h in board_hps if h > 0])
            steal = 6 + opp_blood
            ghuun_remaining = (pred.remaining if pred is not None else None) or {}
            could_ghuun = float(ghuun_remaining.get("BE_287", 0) or 0) > 0
            if opp_class == "DEATHKNIGHT" and could_ghuun and steal >= low_hp:
                out.append(f"防戈霍恩：最低血目标只剩 {low_hp}，对面戈霍恩能偷 {steal} 点（6+鲜血符文 {opp_blood}），可能直接斩杀")
        aoe = float(getattr(pred, "aoe_risk", 0) or 0)
        rem = float(getattr(pred, "removal_risk", 0) or 0)
        board = (snap.get("our") or {}).get("board") or []
        big = [m for m in board if (m.get("atk") or 0) >= 5]
        mana = int((snap.get("opp") or {}).get("max_mana") or 0)
        aoe_names = self._threat_names(pred, mana, tag_rules.RULES["群解"])
        rem_names = self._threat_names(
            pred, mana, lambda c: tag_rules.RULES["单解"](c) and not tag_rules.RULES["群解"](c)
        )
        if aoe >= 0.35 and len(board) >= 3:
            out.append(f"对面清场 {aoe:.0%}：别一次铺满，手里留 1-2 个随从{aoe_names}")
        elif aoe >= 0.2:
            out.append(f"对面可能清场（{aoe:.0%}）：重要的随从别全压上{aoe_names}")
        if rem >= 0.45 and big:
            out.append(f"对面单解 {rem:.0%}：{big[0].get('name')} 会被直接换掉，先上小的探路{rem_names}")
        elif rem >= 0.45:
            out.append(f"对面单解 {rem:.0%}：上大怪前先确认它换不换得掉{rem_names}")
        likely = getattr(pred, "likely_hand", None) or []
        if likely and float(likely[0].get("p") or 0) >= 0.4:
            out.append(f"提防 {likely[0].get('name')}（{float(likely[0]['p']):.0%}）")
        if not out:
            out.append("暂无明显针对牌风险，按正常节奏打")
        return out[:2]

    def _warning(self, st: GameState, pred: Prediction, advice: dict[str, Any]) -> str:
        bits: list[str] = []
        if advice.get("lethal"):
            bits.append("这回合可以斩杀，先走脸")
        ours, opp = st.sides()
        if pred.aoe_risk >= 0.45 and len(ours.board) >= 3:
            bits.append(f"对方约 {pred.aoe_risk:.0%} 概率持有清场，别把随从铺满")
        if ours.health + ours.armor <= 12 and len(opp.board) >= 2:
            bits.append("血量已进入斩杀线，优先换场面或上嘲讽")
        if st.phase == "mulligan" and pred.prior_only:
            bits.append("还没有对方的牌，留牌建议只按职业常见形态给")
        return "；".join(bits)

    def _track_turn(self, st: GameState, advice: dict[str, Any], pred: Prediction) -> None:
        if st.phase not in ("playing", "game_over"):
            return
        if st.effective_turn_owner() != st.our_id:
            return
        if st.phase == "game_over":
            # 击杀和 PLAYSTATE=WON 常在同一批日志里到达：这一帧已经是 game_over，
            # 只补 killed，不新建回合记录。不补的话「赢的那回合」会被复盘冤枉成漏斩。
            if self._turn_rec is not None:
                self._turn_rec.killed = self._turn_rec.killed or st.sides()[1].health <= 0
            return
        road = (advice.get("lines") or [{}])[0].get("title") or ""
        if self._turn_rec is None or self._turn_rec.turn != st.turn:
            if self._turn_rec is not None and not self._turn_rec.killed:
                self._game_turns.append(_turn_as_dict(self._turn_rec))
            ours, opp = st.sides()
            extras = _turn_extras(st, advice)
            snap = advice.get("board_snapshot")
            if snap is not None:
                extras["board"] = snap
            self._turn_rec = review_mod.TurnRecord(
                turn=st.turn,
                lethal_available=bool(advice.get("lethal")),
                lethal_damage=int(advice.get("lethal_damage") or 0),
                mana_left=ours.mana,
                playable=_count_playable(ours.hand, ours.mana, self.cards),
                hand=ours.hand_count,
                our_hp=ours.health,
                opp_hp=opp.health,
                advice=road,
                **extras,
            )
        else:
            ours, opp = st.sides()
            self._turn_rec.mana_left = ours.mana
            self._turn_rec.playable = _count_playable(ours.hand, ours.mana, self.cards)
            self._turn_rec.hand = ours.hand_count
            self._turn_rec.opp_hp = opp.health
            self._turn_rec.killed = self._turn_rec.killed or opp.health <= 0
            extras = _turn_extras(st, advice)
            # 「这回合的建议」取回合开始那一帧；回合内每帧都重算，打完之后只剩
            # 「结束回合」，会把复盘里「建议 vs 实际」的那一栏冲掉
            extras.pop("advice_detail", None)
            for key, value in extras.items():
                setattr(self._turn_rec, key, value)

    def _finish_game(self, st: GameState, won: bool) -> None:
        if self._turn_rec is not None:
            self._game_turns.append(asdict(self._turn_rec))
            self._turn_rec = None
        if not self._game_turns:
            return
        ours, opp = st.sides()
        rec = review_mod.GameRecord(
            ts=datetime.now().isoformat(timespec="seconds"),
            result="win" if won else "loss",
            our_class=ours.class_en or _class_from_seen(st, self.cards),
            opp_class=opp.class_en,
            turns=self._game_turns,
        )
        # 留牌建议是起手那一帧算的；这里只把它和实际保留拼在一起落盘
        mull = dict(getattr(st, "mulligan", {}) or {})
        # 起手被换掉的暗牌留牌时没有 cardId；到收局，打过的牌已经亮过，补回来
        for h in mull.get("hand") or []:
            if h.get("id"):
                continue
            e = st.entities.get(h.get("eid"))
            if e is not None and e.card_id:
                h["id"] = e.card_id
                card = self.cards.get(e.card_id) if self.cards else None
                h["name"] = card.name if card is not None else e.card_id
        saved = self._mulligan_saved or {}
        if mull and saved.get("advice"):
            mull["advice"] = list(saved["advice"])
        _fill_mulligan_from_advice(mull, self.cards)
        # hand 补出的暗牌，kept 里同 eid 的条目也跟着补
        by_eid = {h.get("eid"): h for h in mull.get("hand") or [] if h.get("id")}
        for k in mull.get("kept") or []:
            h = by_eid.get(k.get("eid"))
            if h is not None:
                k["id"] = h["id"]
                k["name"] = h.get("name")
        # 一局一文件写进 data/games/：复盘工作单指向这一条，next 局覆盖 last_review.json 也不影响
        rec.mulligan = mull
        review_mod.append_game(rec)
        game = rec.as_dict()
        self.last_findings = review_mod.summarize(game)
        # 认不出的牌攒成交给人工的清单；这里只记录，绝不自动改 effects.json
        try:
            effects_pending.append_pending(
                list(getattr(st, "unmodelled", [])), self.cards,
                getattr(self, "pending_path", effects_pending.PENDING_PATH))
        except OSError:
            pass
        try:
            import json as _json

            path = LAST_REVIEW_JSON
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(
                _json.dumps(
                    {
                        "ts": rec.ts,
                        "result": rec.result,
                        "our_class": rec.our_class,
                        "opp_class": rec.opp_class,
                        "turns": rec.turns[-1]["turn"] if rec.turns else 0,
                        "turn_details": rec.turns,
                        "mulligan": mull,
                        "findings": list(getattr(self, "last_findings", [])),
                        "issues": list(self._issues),
                        "unmodelled": list(getattr(st, "unmodelled", [])),
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            os.replace(tmp, path)
        except OSError:
            pass
        self._game_turns = []
        self._mulligan_saved = None

    def _record_result(self, st: GameState, pred: Prediction) -> None:
        opp = st.sides()[1]
        # 局末回看：用全部已见牌重新判一次「它到底是什么」。
        truth = self.predictor.retrospect(opp.class_en or "", st.revealed_opp_order)
        # 记对手形态也要用真值：拿预测值记，等于把偏差固化成先验。
        # 这里存显示名 —— posteriors() 是按名字（含「职业·形态」的短名）匹配的。
        if truth.trusted:
            try:
                from . import memory as _memory

                _memory.record_opponent(opp.class_en or "", truth.name)
            except Exception as exc:
                _log_err(f"记录对手形态失败：{type(exc).__name__}: {exc}")
