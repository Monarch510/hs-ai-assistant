"""对外只读视图：英雄、场面、牌库、墓地、可攻击判定。

单独成文件：这组只读状态、不改状态，是 advisor / UI 消费最多的一组接口，
与解析、绑定分开后改动面更清楚。
"""

from __future__ import annotations

from typing import Any

from .cards import cannot_attack_hero, windfury_attacks
from .state_types import (
    Entity, Side, T_ATTACKS_THIS_TURN, T_DIVINE_SHIELD, T_HEALTH, T_HERO_ENTITY,
    T_MAXRESOURCES, T_PLAYER_ID, T_RESOURCES, T_RESOURCES_USED, T_TAUNT,
    T_TEMP_RESOURCES, T_NUM_TURNS_IN_HAND,
    ZONE_DECK, ZONE_GRAVE, ZONE_HAND, ZONE_PLAY, ZONE_SECRET,
    _cached_effect, _clean_text, _int,
)


def _attacks_limit(card, tags: dict) -> int:
    # 卡面是静态识别，日志 tag 是「打出后/被赋予」的动态状态，两者取更高的
    n = windfury_attacks(card)
    if tags.get("MEGA_WINDFURY"):
        return max(n, 4)
    if tags.get("WINDFURY"):
        return max(n, 2)
    return n


class StateViewMixin:
    """只读视图与判定。 GameState 继承它。"""

    def effective_turn_owner(self) -> int | None:
        """当前该谁行动。日志没给 CURRENT_PLAYER 时，用「先手 + 回合奇偶」推。

        回合 1 属于先手，之后严格交替，所以 turn 的奇偶足以确定归属。
        返回 None 表示既没有事件、也没有先手信息，真的不知道。
        """
        if self.turn_owner in (1, 2):
            return self.turn_owner
        if self.first_player in (1, 2) and self.turn:
            return self.first_player if self.turn % 2 == 1 else 3 - self.first_player
        return None

    def sides(self) -> tuple[Side, Side]:
        """(我方, 对方)。统一入口，避免外部到处写 _side(self.our_id)。"""
        self._fix_our_id_by_name()
        return self._side(self.our_id), self._side(self.opp_id)

    def player_entity(self, pid: int) -> Entity | None:
        eid = self.player_ids.get(pid)
        if eid is not None:
            return self.entities.get(eid)
        # 回退：找 tag 30 == pid 的实体
        for e in self.entities.values():
            if e.tags.get(T_PLAYER_ID) == pid:
                self.player_ids[pid] = e.id
                return e
        return None

    def hero(self, pid: int) -> Entity | None:
        # _hero_entities 按 controller 建（CREATE_GAME 的 HERO_ENTITY），比玩家实体上
        # 的同名标签可靠：宠物/玩家名也会带 PLAYER_ID、HERO_ENTITY，盲信玩家实体会把
        # 双方英雄都指成同一个，实测表现为「对手职业被判成我方」。
        hero_id = self._hero_entities.get(pid)
        if isinstance(hero_id, int):
            e = self.entities.get(hero_id)
            if e is not None and e.controller in (None, pid):
                return e
        # 次选：玩家实体上的 HERO_ENTITY（老日志 / 手工构造的状态走这条），
        # 同样要校验归属，别让它反过来把正确映射覆盖掉
        pe = self.player_entity(pid)
        if pe is not None:
            hid = pe.tags.get(T_HERO_ENTITY)
            cand = self.entities.get(hid) if isinstance(hid, int) else None
            if cand is not None and cand.controller in (None, pid):
                self._hero_entities[pid] = cand.id
                return cand
        # 兜底：按 controller 找在场英雄，脏映射也能自愈
        for e in self.entities.values():
            if e.controller == pid and (e.card_id or "").upper().startswith("HERO"):
                self._hero_entities[pid] = e.id
                return e
        return None

    def _name(self, card_id: str | None) -> str | None:
        if not card_id:
            return None
        if self.cards:
            c = self.cards.get(card_id)
            if c:
                return c.name
        return card_id

    def _grave_view(self, e) -> dict[str, Any]:
        """墓地里的一只随从。用卡面原始数值，因为死掉的实体标签会被清零。"""
        card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
        text = (card.text if card else "") or ""
        return {
            "id": e.card_id,
            "name": card.name if card else self._name(e.card_id),
            "cost": card.cost if card else 0,
            "atk": card.atk if card else 0,
            "hp": card.health if card else 0,
            "text": text,
            "deathrattle": ("亡语" in text) or bool(card and card.has("DEATHRATTLE")),
            "dropped_turn": (self.grave_meta.get(e.id) or (0, 0))[0],
            "seq": (self.grave_meta.get(e.id) or (0, 0))[1],
        }

    def _side(self, pid: int) -> Side:
        s = Side(player_id=pid)
        h = self.hero(pid)
        if h is not None:
            self._hero_stats(s, h)
        pe = self.player_entity(pid)
        # 疲劳跟读没读到法力无关，别塞在 RESOURCES 分支里
        fatigue = _int(pe.tags.get("FATIGUE")) if pe is not None else None
        s.fatigue = fatigue or 0
        res = _int(pe.tags.get(T_RESOURCES)) if pe is not None else None
        if res is None:
            # 没读到 RESOURCES 标签才按回合推算；读到 0 是合法读数，不能覆盖
            s.max_mana, s.mana = self._mana_from_turn(pid)
        else:
            used = _int(pe.tags.get(T_RESOURCES_USED)) or 0
            # 幸运币这类会给「临时法力」，不算进上限但可用来出牌
            temp = _int(pe.tags.get(T_TEMP_RESOURCES)) or 0
            s.mana = max(0, res - used + temp)
            # MAXRESOURCES 才是上限；RESOURCES 是剩余，花掉之后会偏低
            mx = _int(pe.tags.get(T_MAXRESOURCES)) if pe is not None else None
            s.max_mana = mx if mx is not None else res

        hand, deck, board, secrets, grave, weapon, hp = [], [], [], [], [], None, None
        quests, ongoing = [], []
        for e in self.entities.values():
            if e.controller != pid or e.id == 1:   # 1 是 GameEntity，别当手牌/随从
                continue
            if e.zone == ZONE_HAND:
                card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
                # 附魔（挂在手牌上的 buff）不是牌，不能算进手牌
                if card is not None and card.type == "ENCHANTMENT":
                    continue
                hand.append(e)
            elif e.zone == ZONE_DECK:
                deck.append(e)
            elif e.zone == ZONE_PLAY:
                card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
                if card is not None and card.type == "HERO_POWER":
                    hp = e
                elif card is not None and card.is_weapon:
                    weapon = self._card_view(e)
                elif card is None or card.is_minion:
                    board.append(e)
            elif e.zone == ZONE_GRAVE:
                card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
                if card is not None and card.is_minion:
                    grave.append(e)
            elif e.zone == ZONE_SECRET:
                kind = self._secret_zone_kind(e)
                if kind == "quest":
                    quests.append(self._quest_view(e))
                elif kind == "ongoing":
                    ongoing.append(self._secret_zone_view(e))
                else:
                    secrets.append(self._card_view(e))

        hand.sort(key=lambda x: (x.zone_pos or 0, x.id))
        board.sort(key=lambda x: (x.zone_pos or 0, x.id))
        s.hand = [self._card_view(e) for e in hand if e.card_id]
        s.hand_count = len(hand)
        s.board = [self._card_view(e) for e in board if self._is_minion(e)]
        # 牌库数首选实体计数：初始牌库实体集合里 zone 还是 DECK 的个数，
        # 起手 3/4 张在换牌阶段就离开了 DECK，天然计入。
        # 没赶上 CREATE_GAME（中途启动/日志片段）才退回「卡组张数 − 已抽到」估算。
        deck_ids = self._deck_ids.get(pid)
        if deck_ids:
            s.deck_count = sum(
                1 for eid in deck_ids
                if self.entities.get(eid) is not None
                and self.entities[eid].zone == ZONE_DECK
            )
        else:
            drawn = self.our_drawn if pid == self.our_id else self.opp_drawn
            if pid != self.our_id and "opp" not in self._draw_seen:
                # 对手玩家实体整局没有 NUM_CARDS_DRAWN_THIS_TURN：只能按
                # 30 − 手牌 − 场面 粗估（墓地/奥秘/疲劳都没算），标成不可靠，
                # 别让预判把恒 30 或这个粗估当成真实牌库。
                drawn = min(self.deck_size, len(hand) + len(board))
                self.opp_drawn = drawn
                self._opp_drawn_estimated = True
                s.deck_estimated = True
            s.deck_count = max(0, self.deck_size - drawn)
        # 发现/抉择的未选选项会被销毁进 GRAVEYARD，但它们从没上场，不能当复活目标
        s.graveyard = [self._grave_view(e) for e in grave
                       if e.card_id and e.id in self._ever_board]
        # 隐藏奥秘没有 cardId：用空位占位，数量照样要算进去。
        # 已知牌排在前面，界面读列表时顺序稳定。
        known = [x["id"] for x in secrets if x.get("id")]
        s.secrets = known + [""] * (len(secrets) - len(known))
        s.quests = quests
        s.ongoing = ongoing
        s.weapon = weapon
        s.hero_power = self._card_view(hp) if hp is not None and hp.card_id else None
        return s

    def _hero_stats(self, s: Side, h: Entity) -> None:
        s.armor = h.armor
        class_raw: str | None = None
        if self.cards:
            c = self.cards.get(h.card_id)
            if c and c.card_class and c.card_class != "NEUTRAL":
                class_raw = c.card_class
        if class_raw is None:
            class_raw = self._class_from_hero_power(h)
        if class_raw:
            from .cards import CLASS_CN

            s.class_en = class_raw
            s.class_cn = CLASS_CN.get(class_raw, class_raw)
        # 英雄血量 = HEALTH - DAMAGE；HEALTH 缺失时按 30 处理。
        # 用 is None 判缺失：HEALTH=0 是合法值，or 30 会把它兜成 30
        base = _int(h.tags.get(T_HEALTH))
        if base is None:
            base = 30
        s.health = max(0, base - h.damage)

    def _class_from_hero_power(self, hero: Entity) -> str | None:
        """英雄皮肤牌的 cardClass 常常是 NEUTRAL/缺失，用英雄技能反推职业。"""
        for e in self.entities.values():
            if e.controller != hero.controller or e.zone != ZONE_PLAY or not e.card_id:
                continue
            if not self.cards:
                continue
            c = self.cards.get(e.card_id)
            if c and c.type == "HERO_POWER" and c.card_class and c.card_class != "NEUTRAL":
                return c.card_class
        return None

    def _mana_from_turn(self, pid: int) -> tuple[int, int]:
        """日志里没给法力水晶标签时的回退：TURN 是半回合计数，第 1/3/5… 回合属于先手方。"""
        t = max(1, self.turn or 1)
        mx = (t + 1) // 2 if pid == (self.first_player or 1) else t // 2
        mx = max(0, min(10, mx))
        return mx, mx

    def _is_minion(self, e: Entity) -> bool:
        if e.zone != ZONE_PLAY:
            return False
        if (e.card_id or "").upper().startswith("HERO"):
            return False
        if self.cards and e.card_id:
            c = self.cards.get(e.card_id)
            if c is not None:
                # 附魔/地标/英雄技能会挂着 ATK/HEALTH 标签，但它们不是随从
                return c.is_minion
        return e.atk is not None and e.health is not None

    def note_cthun_choice(self, names) -> None:
        """从「选择并触发克苏恩技能」的选项里记录已经用过哪几个。"""
        offered = set()
        for name in names or ():
            text = str(name or "")
            for skill in self.CTHUN_SKILLS:
                if skill in text:
                    offered.add(skill)
        # 同一个克苏恩的技能不能重复选，所以「没出现在选项里」= 已经用过。
        # 之前把「选项里出现的」当成用过的，四个技能一出现就全记上了，
        # 结果第一次触发就显示强化 ×4。
        if len(offered) >= 2:
            self.cthun_used = {s for s in self.CTHUN_SKILLS if s not in offered}

    def cthun_view(self) -> dict[str, Any]:
        """本局已用过的克苏恩技能（全局计数；按实例区分在 advisor 层做）。"""
        used = set(self.cthun_used)
        ordered = [s for s in self.CTHUN_SKILLS if s in used]
        return {"used": ordered, "count": len(ordered), "total": 4,
                "tripled": len(ordered) >= 4}

    def _secret_zone_kind(self, e: Entity) -> str:
        """SECRET 区混着任务、奥秘、咒符三类，别把任务当成奥秘。

        日志标签优先：隐藏牌没有 cardId，而且任务/咒符打出前 SECRET=0，
        单看 SECRET 标签会把它们全算成奥秘。卡牌库只作兜底。
        """
        tags = e.tags
        card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
        text = str(card.text or "") if card else ""
        if (tags.get("QUEST") in (1, "1") or tags.get("OBJECTIVE") in (1, "1")
                or tags.get("QUEST_PROGRESS_TOTAL") is not None
                or tags.get("QUEST_PROGRESS") is not None
                or (card is not None and (
                    "QUEST" in card.mechanics
                    or any(k in text for k in ("任务：", "任务线：", "支线任务："))))):
            return "quest"
        if (tags.get("SIGIL") in (1, "1") or "咒符" in text
                or (card is not None and "SECRET" not in card.mechanics
                    and "奥秘：" not in text and tags.get("SECRET") not in (1, "1"))):
            return "ongoing"
        return "secret"

    def _secret_zone_view(self, e: Entity) -> dict[str, Any]:
        view = self._card_view(e)
        return {"id": view["id"], "name": view["name"]}

    def _quest_view(self, e: Entity) -> dict[str, Any]:
        view = self._secret_zone_view(e)
        view["progress"] = _int(e.tags.get("QUEST_PROGRESS"))
        view["total"] = _int(e.tags.get("QUEST_PROGRESS_TOTAL"))
        return view

    @staticmethod
    def _mechanic_or_tag(card, mechanic: str, tag) -> bool:
        # 0 是合法读数（沉默），不能用 or 当成「没读到」退回卡面
        if tag is not None:
            return bool(tag)
        return bool(card.has(mechanic)) if card else False

    def _card_view(self, e: Entity) -> dict[str, Any]:
        card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
        base_hp = card.health if card else 0
        # 当前血量 = 上限（HEALTH 标签或卡面）- 累计伤害（DAMAGE）
        # 之前只看 HEALTH，受伤的随从会显示成满血
        limit = _int(e.tags.get(T_HEALTH))
        if limit is None:
            limit = base_hp or 0
        hp = max(0, limit - (e.damage or 0))
        atk = e.atk
        if atk is None:
            atk = card.atk if card else 0
        view: dict[str, Any] = {
            "id": e.card_id or "",
            "entity_id": e.id,
            "name": card.name if card else (e.card_id or "?"),
            "cost": (_int(e.tags.get("COST")) if _int(e.tags.get("COST")) is not None
                     else (card.cost if card else 0)),
            "type_cn": card.type_cn if card else "",
            "atk": atk,
            "health": max(0, hp),
            "durability": e.tags.get("DURABILITY"),
            "dormant": e.tags.get("DORMANT") in (1, "1", True),
            "attackable": e.tags.get("ATTACKABLE"),
            "woke_turn": self.woke_turn.get(e.id),
            "attacks_used": _int(e.tags.get(T_ATTACKS_THIS_TURN)) or 0,
            "turns_in_hand": _int(e.tags.get(T_NUM_TURNS_IN_HAND)) or 0,
            "drawn_this_turn": e.id in self._drawn_this_turn,
            "played_turn": self.played_turn.get(e.id),
            "turn_now": self.turn,
            "keyword": card.keyword_cn if card else "",
            "damage": e.damage,
            # 日志标签是实时状态（沉默/赋予会翻转），优先于静态卡面机制；只在没读到标签时才退卡面
            "taunt": self._mechanic_or_tag(card, "TAUNT", e.tags.get(T_TAUNT)),
            "divine_shield": self._mechanic_or_tag(card, "DIVINE_SHIELD", e.tags.get(T_DIVINE_SHIELD)),
            "can_attack": self.can_attack(e),
            "exhausted": e.tags.get("EXHAUSTED") in (1, "1", True),
            "text": _clean_text(card.text if card else ""),
            "effect": _cached_effect(self, e.card_id),
            "fresh": self.played_turn.get(e.id) == self.turn,
            "zone": e.zone,
            "max_attacks": _attacks_limit(card, e.tags),
            "cannot_attack_hero": cannot_attack_hero(card),
        }
        return view

    def can_attack(self, e: Entity) -> bool:
        """这个随从现在能不能攻击。

        依据三条：①它是我方/行动方 ②没被 EXHAUSTED（刚上场/已攻击过/被冻结）
        ③攻击次数没用完（风怒 2 次、超级风怒 4 次）。以前只数攻击次数，会把「刚下的随从」
        误判成能攻击 —— 那会让建议里出现根本打不出去的操作。
        """
        if e.zone != ZONE_PLAY or e.controller is None:
            return False
        # turn_owner 在日志里经常是 None，用推断出来的归属，否则谁都攻击不了
        if self.effective_turn_owner() != e.controller:
            return False
        card = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
        atk = e.atk if e.atk is not None else (card.atk if card else 0)
        if atk <= 0:
            return False
        # 客户端给了明确状态就以它为准（比拿 EXHAUSTED 推断准）
        if e.tags.get("ATTACKABLE") is not None:
            return bool(_int(e.tags.get("ATTACKABLE")) or 0)
        # 不能用 EXHAUSTED 直接判死：有些随从在手牌阶段就被打了 EXHAUSTED=1，
        # 进场后客户端不再下发 0，会一直「不能攻击」。改成按「入场回合 + 本回合是否攻击过」。
        played = self.played_turn.get(e.id)
        if played is not None and played >= self.turn:
            return False
        if e.id in self.attacked_this_turn:
            return False
        if e.tags.get("FROZEN") in (1, "1", True):
            return False
        limit = _attacks_limit(card, e.tags)
        if (e.tags.get(T_ATTACKS_THIS_TURN) or 0) >= limit:
            return False
        return True
