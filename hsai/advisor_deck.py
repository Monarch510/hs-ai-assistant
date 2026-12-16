"""牌库生命周期：重读卡组、选中一套、自动认牌、算出「还剩什么」。

单独成文件：这组只在局首和卡组变化时动状态，和预判/建议那组互不牵连。
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from . import decks as decks_mod
from . import tag_rules
from .model import deck_weights
from .state import GameState


class AdvisorDeckMixin:
    """牌库生命周期行为。Advisor 继承它。"""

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
