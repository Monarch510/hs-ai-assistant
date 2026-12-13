"""把 Power.log 事件流归约成对局状态。

对外只暴露「怎么打牌的人会关心的东西」：双方英雄、手牌、场面、牌库、回合、阶段。

关于 tag 编号的一点说明
----------------------
客户端日志只给数字 tag，不给语义名。这里用的编号取自长期稳定的公开解析约定，
但为了不让单个编号出错就毁掉整个工具，每一处读取都有回退：
血量/攻击优先读 tag，读不到就用卡牌库基础值减去 DAMAGE；
法力优先读 RESOURCES，读不到就按回合数推算。这样即使某个编号变了，工具只会降级，不会崩。
"""

from __future__ import annotations

from collections import Counter, deque
from typing import Any, Iterable

from . import powerlog as pl
from .model import parse_effect
from .cards import CardDB, windfury_attacks, cannot_attack_hero, _norm_cost
# 类型 / 纯工具层移到 state_types；门面显式 re-export 维持原有 import 面。
# _EFFECT_CACHE 与子模块里的是同一个可变字典对象，门面可写；代码里没有任何
# 地方对它重新赋值（只有 .get / [] 写），所以两处始终指向同一份缓存。
from .state_types import (
    T_ZONE, T_CONTROLLER, T_ATK, T_HEALTH, T_DAMAGE, T_PLAYER_ID,
    T_PLAYSTATE, T_TURN, T_CURRENT_PLAYER, T_RESOURCES, T_RESOURCES_USED,
    T_MAXRESOURCES, T_TEMP_RESOURCES, T_ARMOR, T_TAUNT, T_DIVINE_SHIELD, T_COST,
    T_NUM_TURNS_IN_HAND, T_HERO_ENTITY, T_ATTACKS_THIS_TURN, T_CORPSES,
    ZONE_PLAY, ZONE_DECK, ZONE_HAND, ZONE_GRAVE, ZONE_SECRET, ZONE_SETASIDE,
    Entity, Side, _EFFECT_CACHE, _cached_effect, _clean_text, _int,
)


def _attacks_limit(card, tags: dict) -> int:
    # 卡面是静态识别，日志 tag 是「打出后/被赋予」的动态状态，两者取更高的
    n = windfury_attacks(card)
    if tags.get("MEGA_WINDFURY"):
        return max(n, 4)
    if tags.get("WINDFURY"):
        return max(n, 2)
    return n


class GameState:
    """一次对局的可变状态。每次 apply 事件后都可以随时读取视图。"""

    def __init__(self, cards: CardDB | None = None) -> None:
        self.cards = cards
        self.reset()

    def reset(self) -> None:
        # 局与局之间必须隔离：抽牌数、墓地、休眠/入场回合、克苏恩进度
        self.entities: dict[int, Entity] = {}
        self.player_ids: dict[int, int] = {}  # player_id -> entity id
        self.our_id: int = 1
        self.opp_id: int = 2
        self._our_id_locked = False
        # 「按可见手牌翻面」只做一次：本局内有效，跨局必须清零，否则第二局
        # 永远提前 return，而第一次启动永远是对的 —— 极难复现。
        self._id_by_hand_done = False
        self.turn = 0
        self.turn_owner: int | None = None
        # STEP 才是当前阶段；收尾的 MAIN_END/CLEANUP/NEXT 比 TURN 切换早到，
        # 是「结束回合生效」的第一个信号。NEXT_STEP 是下一步预告，回合开头
        # 就发，别拿它判结束。按回合号幂等：两条管线各打一遍。
        self.turn_ending = False
        self.end_turn_seq = 0
        self._end_turn_last_turn: int | None = None
        self.playstate = 0
        self.phase = "idle"
        self.game_started = False
        self.game_over = False
        self.winner: int | None = None
        self.mulligan_done = False
        self.revealed_opp_order: list[str] = []
        self.revealed_turns: dict[str, int] = {}
        self.our_hand_ids: list[str] = []
        self.our_played: list[str] = []
        self.our_deck_ids: list[str] = []
        self.log: deque[str] = deque(maxlen=60)
        # 出牌流水：谁、打了什么、引擎把它理解成了什么
        self.feed: deque[dict[str, Any]] = deque(maxlen=24)
        # 已经离手的实体：防止「过期的引用行」把打出的牌又塞回手牌
        self._left_hand: set[int] = set()
        # 真正上过场的实体：发现/抉择的未选选项会被销毁进墓地，但从没上场
        self._ever_board: set[int] = set()
        # (谁, 实体 id) -> 记录时的回合号。同一张牌在同一回合只记一次：
        # 两条管线会把同一次出牌打印两遍，间隔可能超过几条记录。
        self._fed: dict[tuple[str, int], int] = {}
        # 本局出现过「引擎看不懂效果」的牌，供对局结束时的说明使用
        self.unmodelled: list[str] = []
        # 实体 -> 它进入战场的回合数（判断突袭刚入场用）
        self.played_turn: dict[int, int] = {}
        # 实体 -> 从休眠醒来的回合（醒来当回合不能攻击）
        self.woke_turn: dict[int, int] = {}
        # 我方抽到的牌数（牌库→手牌），用来算牌库剩余：30 - 抽到
        self.our_drawn: int = 0
        # 按卡名记已离开牌库的张数，明细靠它倒推；our_hand_ids 去重，不能当计数用
        self.our_left_deck: Counter[str] = Counter()
        # 对手抽到的牌数。日志里这个计数器双方都有，只记我方会让
        # 「对手牌库数 = 30 − 我方抽牌数」，而预判拿它当分母算概率。
        self.opp_drawn: int = 0
        # 我方「从手牌打出」的随从数（被动技能按这个计数；召唤物不算）
        self.our_minions_played: int = 0
        self._counted_minions: set[int] = set()
        # 卡组张数，也是抽牌计数的物理上限；登记过卡组时由 advisor 同步。
        self.deck_size: int = 30
        # 日志里每回合有「本回合抽了几张」的计数器。按 方 → 回合 → 已见 value
        # 记一份：两条管线会把同一次抽牌各打一遍，段间还会回落再涨，
        # 只有「这个 (方, 回合, value) 没见过」才算一次，幂等不靠数值推断。
        self._draw_seen: dict[str, dict[int, set[int]]] = {}
        # 对手整局没有这条标签时 opp_drawn 是粗估；真标签一到就丢掉重算
        self._opp_drawn_estimated: bool = False
        # 初始牌库实体集合：CREATE_GAME 时「凭空出现在 DECK」的那批牌。
        # 牌库数 = 集合里 zone 还是 DECK 的实体数，不再用「30 − 抽牌数」去估。
        self._deck_ids: dict[int, set[int]] = {}
        # 实体 -> (死亡回合, 死亡顺序)；顺序按发生先后递增
        self.attacked_this_turn: set[int] = set()
        # 每只克苏恩各自用过哪些技能（key = 触发源实体 id）
        self._choice_source: dict = {}
        self.grave_meta: dict[int, tuple[int, int]] = {}
        self._grave_seq: int = 0
        # 克苏恩的四个技能：整局里分别触发过没有（集齐四个后它的技能效果 ×4）
        self.cthun_used: set[str] = set()
        # 当前待做的选择（发现/抉择/弃牌等）：选项列表 + 来源牌
        self.choice: dict[str, Any] | None = None
        # 先手是谁：手里有幸运币的一定是后手（客户端固定规则）
        self.first_player: int | None = None
        self._pending_names: list[str] = []
        self._last_cp_name: str | None = None     # 最近一条「轮到他」但还没认出的名字
        self._first_player_name: str | None = None
        self._choice_player_name: str | None = None
        # 每回合我方真正做了什么（局后对照建议用）
        self.turn_actions: dict[int, list[str]] = {}
        # 本局我方打出的符文（戈霍恩偷血按鲜血符文计数加成）
        self.runes_played: dict[str, int] = {"blood": 0, "frost": 0, "unholy": 0}
        self.last_rune: dict[str, int] = {}
        # 对手打出的符文：对手戈霍恩的偷血威胁也按鲜血符文加成
        self.opp_runes_played: dict[str, int] = {"blood": 0, "frost": 0, "unholy": 0}
        # 对手每回合出牌数（飞车劫掠按上回合数估复制张数）
        self.opp_plays: dict[int, int] = {}
        # 我方本局残骸数（残骸遍野按此算伤害）
        self.corpses: int = 0
        # 影叶入侵：player_id -> 存入瓶子的溢出伤害（10 − 实际伤害）
        self.shadowleaf_bottle: dict[int, int] = {}
        # 刚打出影叶入侵、还没等到伤害事件的玩家（等那个事件算溢出）
        self._shadowleaf_pending: dict[int, int] = {}
        # 本回合从牌库进手的实体（误炸「快枪」按手牌里有没有这类牌判）
        self._drawn_this_turn: set[int] = set()
        # 萤光虫群溢出存瓶：player_id -> 数量（虫群 10 只，场上限 7）
        self.glowfly_bottle: dict[int, int] = {}
        # 本局实付 2 费的牌数（青玉守卫按这个数给拿到的牌减费）
        self.two_cost_played: int = 0
        # 兆示：每方每局一个全局计数，衍生随从的发现费用按次数升档
        self.zhaoshi: dict[str, int] = {"our": 0, "opp": 0}
        # 起手留牌与发现选中：局末复盘对照「引擎会怎么留/选」的唯一依据
        self.mulligan: dict[str, Any] = {}
        self._mulligans: dict[int, dict[str, Any]] = {}
        self.choice_picks: list[dict[str, Any]] = []
        self._mulligan_pending = False
        self._mulligan_collecting = False
        # 英雄技能打过的目标：{回合: [{card_id, damage, target_name, target_hp}]}
        self.turn_hero_targets: dict[int, list[dict[str, Any]]] = {}
        self._hero_fed: set[tuple] = set()
        self._hero_entities: dict[int, int] = {}
        self._name_player: dict[str, int] = {}
        self._create_ts: str = ""
        self._last_attack_key: tuple[int, Any, Any] | None = None

    def apply_many(self, events: Iterable[pl.Event]) -> None:
        for ev in events:
            self.apply(ev)

    def apply(self, ev: pl.Event) -> None:
        kind = ev.kind
        # 任何事件只要带了实体引用，就顺手同步（选择/目标行里的 zone 是权威的）
        for ref in ev.data.get("refs") or ():
            self._sync_ref(ref)
        if kind == "create_game":
            # 同一局会从 GameState 和 PowerTaskList 两个来源各打一条 CREATE_GAME。
            # 时间戳相同 -> 是同一条，不能当成新局把已解析的状态清掉。
            if ev.time and ev.time == self._create_ts:
                return
            self.reset()
            self._create_ts = ev.time
            self.game_started = True
            self.phase = "mulligan"
            self._note("对局开始")
            return
        if not self.game_started:
            # 有些日志片段没有 CREATE_GAME 头，也尽量解析
            self.game_started = True
            self.phase = "mulligan"
        if kind == "block_start" and (ev.data.get("type") or "") == "ATTACK":
            r = ev.data.get("ref") or {}
            t = ev.data.get("target_ref") or {}
            if r.get("controller") == self.our_id and r.get("name") and t.get("name"):
                # 同一次攻击会被 GameState / PowerTaskList 各打一遍，按「回合+双方」去重
                key = (self.turn, r.get("id"), t.get("id"))
                if key != self._last_attack_key:
                    self._last_attack_key = key
                    self.turn_actions.setdefault(self.turn, []).append(f"{r['name']} 攻击 {t['name']}")
            return
        if kind == "choice_sent":
            self._on_choice_sent(ev)
            return
        if kind == "entity":
            self._on_entity(ev)
        elif kind == "full_entity":
            self._on_full_entity(ev)
        elif kind == "show_entity" or kind == "change_entity":
            self._on_show_entity(ev)
        elif kind == "tag_change":
            self._on_tag_change(ev)
        elif kind == "block_start":
            self._on_block_start(ev)
        elif kind == "choices":
            self._on_choices(ev)
        elif kind == "chosen":
            if self.choice is not None:
                self._record_choice_pick(ev)
                self.choice = None
        elif kind == "entity_update":
            for ref in ev.data.get("refs") or []:
                self._sync_ref(ref)
        elif kind == "hide_entity":
            eid = ev.data.get("entity")
            e = self.entities.get(eid)
            if e is not None:
                # HIDE_ENTITY 是「把这张牌重新藏起来」（换牌回库、开局触发结束），
                # 实体本身还活着：只抹掉身份。整个删掉会把 zone/controller 一起丢，
                # 牌库计数和归属都会少一块。
                e.card_id = None

    def _entity(self, eid: int) -> Entity:
        e = self.entities.get(eid)
        if e is None:
            e = Entity(id=eid)
            self.entities[eid] = e
        return e

    @property
    def create_ts(self) -> str:
        """本局 CREATE_GAME 的时间戳（HH:MM:SS.frac），供按开局时间挑卡组。"""
        return self._create_ts or ""

    def _on_entity(self, ev: pl.Event) -> None:
        d = ev.data
        eid = d.get("entity")
        if eid is None:
            return
        e = self._entity(eid)
        if d.get("role") == "player" and d.get("player_id"):
            pid = int(d["player_id"])
            self.player_ids[pid] = eid
            e.controller = pid
            e.tags[T_PLAYER_ID] = pid
            # 不按 GameAccountId 判断「谁是我方」：练习模式下两边都有真账号，会判反。
            # 交给 _track_visibility 用「只有自己的手牌有 card_id」来定。

    def _on_full_entity(self, ev: pl.Event) -> None:
        d = ev.data
        eid = d.get("entity")
        if eid is None:
            return
        e = self._entity(eid)
        ref = d.get("ref") or {}
        if d.get("card_id"):
            e.card_id = d["card_id"]
        if ref.get("zone") is not None:
            prev_zone = e.zone
            e.zone = _int(ref["zone"])
            e.tags[T_ZONE] = e.zone
            self._note_deck_move(e, prev_zone, e.zone)
            if e.zone == ZONE_DECK:
                self._deck_collect(e, 0)
        if ref.get("zone_pos") is not None:
            e.zone_pos = _int(ref["zone_pos"])
        if ref.get("controller") is not None:
            e.controller = _int(ref["controller"])
            e.tags[T_CONTROLLER] = e.controller
        if e.card_id:
            self._track_visibility(e)

    def _on_show_entity(self, ev: pl.Event) -> None:
        d = ev.data
        eid = d.get("entity")
        if eid is None:
            return
        e = self._entity(eid)
        if d.get("card_id"):
            e.card_id = d["card_id"]
        ref = d.get("ref") or {}
        # show_entity 是「让你看一眼这张牌」，头部引用带的是旧快照：
        # 实体已经有 zone 时绝不能被它盖回去（否则刚抽到手的牌会被打回牌库）。
        if ref.get("zone") is not None and e.zone in (0, None):
            e.zone = _int(ref["zone"])
        if ref.get("controller") is not None:
            e.controller = _int(ref["controller"])
        self._track_visibility(e)

    def _on_tag_change(self, ev: pl.Event) -> None:
        d = ev.data
        tag = d.get("tag")
        val = d.get("value")
        if tag is None:
            return
        ref = d.get("ref") or {}
        name = ref.get("name")
        eid = d.get("entity")

        # CURRENT_PLAYER=1 表示「现在轮到这个人」：上一条没绑上的名字只属于
        # 上一回合，必须作废。不清的话，对手上一回合没出牌时，这个名字会被
        # 我方下一回合的第一个动作绑给我方（实测两个名字都指向玩家 1，
        # 之后对手回合全被判成「我方回合」）。
        if tag == T_CURRENT_PLAYER and val == 1:
            self._last_cp_name = None

        # 玩家实体在日志里只按名字引用（`Entity=Player#1234`），没有实体 id。
        # CURRENT_PLAYER=1 出现时说明轮到这个人了 —— 这是唯一可靠的「名字 → 玩家」时机。
        pid_from_name: int | None = None
        if eid is None:
            if not name:
                return
            # FIRST_PLAYER 是按名字给的：不管这个名字认没认出来，先抓住它。
            # 名字已经绑定时也不能漏（否则轮到我们先手时永远推不出先手是谁）。
            if tag == "FIRST_PLAYER" and isinstance(val, int) and val == 1:
                self._first_player_name = name
                self._infer_first_from_name()
                return
            pid_from_name = self._name_player.get(name)
            if pid_from_name is None:
                if tag != T_CURRENT_PLAYER or val != 1:
                    return
                bound = set(self._name_player.values())
                if len(bound) == 1:
                    # 已经认出一个人的名字了，那这个新名字只能是另一位
                    pid_from_name = 3 - next(iter(bound))
                elif self.turn_owner in (1, 2) and self.turn_owner not in bound:
                    # 开局时 GameEntity 那条数字引用已经告诉我们先手是谁
                    pid_from_name = self.turn_owner
                elif self.first_player in (1, 2) and self.turn >= 1:
                    # 先手由「谁拿了幸运币」确定（后手才有币），据此推回合归属
                    pid_from_name = (
                        self.first_player if self.turn % 2 == 1 else 3 - self.first_player
                    )
                else:
                    # 名字认不出：记下来，等「他打出一张牌」时反推；
                    # 但回合归属不能一直空着 —— 回合严格交替，从上一个归属翻过去。
                    if name not in self._pending_names:
                        self._pending_names.append(name)
                    self._last_cp_name = name
                    if self.turn_owner in (1, 2):
                        self.turn_owner = 3 - self.turn_owner
                    elif self.first_player in (1, 2) and self.turn:
                        self.turn_owner = (self.first_player if self.turn % 2 == 1
                                           else 3 - self.first_player)
                    return
                self._name_player[name] = pid_from_name
                self._infer_first_from_name()
                self._note(f"识别玩家：{name} = 玩家{pid_from_name}")
            eid = self.player_ids.get(pid_from_name)
            if eid is None:
                # 中途启动时没见过 CREATE_GAME，没有玩家实体。
                # 但「轮到谁」这件事只依赖玩家编号，不需要实体 —— 照常处理。
                if tag == T_CURRENT_PLAYER and isinstance(val, int):
                    if val == 1:
                        expected = None
                        if self.first_player in (1, 2) and self.turn:
                            expected = (self.first_player if self.turn % 2 == 1
                                        else 3 - self.first_player)
                        if expected is None or pid_from_name == expected:
                            if pid_from_name != self.turn_owner:
                                self.turn_owner = pid_from_name
                                self._wake_up(pid_from_name)
                    elif val == 0 and self.turn_owner == pid_from_name:
                        self.turn_owner = None
                return

        # 回合结束：只认 STEP 的收尾阶段。NEXT_STEP=MAIN_END 是回合刚进
        # MAIN_ACTION 时发的下一步预告，拿它判结束会让整个我方回合都挂着
        # 「回合已结束」。留牌流程也会走一次 MAIN_END，故只认对局中；
        # GameState 与 PowerTaskList 各打一遍，按回合号只算一次。
        if tag == "STEP" and eid == 1:
            if self.phase == "playing" and val in ("MAIN_END", "MAIN_CLEANUP", "MAIN_NEXT"):
                if self.turn != self._end_turn_last_turn:
                    self._end_turn_last_turn = self.turn
                    self.end_turn_seq += 1
                    self._note("回合结束")
                self.turn_ending = True
            elif val in ("MAIN_READY", "MAIN_START_TRIGGERS", "MAIN_START", "MAIN_ACTION"):
                self.turn_ending = False

        e = self._entity(eid)
        prev_zone = e.zone
        e.tags[tag] = val
        if tag == T_ZONE and isinstance(val, int):
            e.zone = val
            if val == ZONE_GRAVE and e.id not in self.grave_meta:
                self._grave_seq += 1
                self.grave_meta[e.id] = (self.turn, self._grave_seq)
            if (val == ZONE_PLAY and prev_zone in (ZONE_HAND, ZONE_DECK)
                    and e.controller == self.our_id and e.id not in self._counted_minions):
                _c = self.cards.get(e.card_id) if (self.cards and e.card_id) else None
                if _c is not None and _c.is_minion:
                    self.our_minions_played += 1
                    self._counted_minions.add(e.id)
            if e.controller == self.our_id:
                # 进出牌库都要记：抽牌(-1)、换牌回库(+1)、塞进牌库(+1)、
                # 从牌库被拉出/爆牌(-1)。这样 30 张 + 净变化 才是真实剩余。
                if prev_zone == ZONE_HAND and val == ZONE_DECK:
                    # 换牌回库：牌库变多
                    self.our_drawn = max(0, self.our_drawn - 1)
                elif prev_zone != ZONE_DECK and val == ZONE_DECK:
                    # 往牌库里塞牌（洗入、置于牌库顶等）：牌库变多
                    self.our_drawn = max(0, self.our_drawn - 1)
                self._note_deck_move(e, prev_zone, val, ref.get("card_id"))
                # 抽牌不再按区域变化计（会重复），统一走 NUM_CARDS_DRAWN_THIS_TURN
            if val == ZONE_DECK:
                self._deck_collect(e, prev_zone)
            self._on_zone_change(e, prev_zone, val)
        elif tag == T_PLAYER_ID and isinstance(val, int):
            self.player_ids[val] = eid
        elif tag == T_PLAYSTATE and isinstance(val, int):
            self.playstate = val
            if val in (3, 4, 5, 6, 7):
                self.game_over = True
                self.phase = "game_over"
                # PLAYSTATE 永远是「这个实体自己」的结果：他要嘛 WON 要嘛 LOST，
                # 不能忽略是谁就套到我方头上（否则对面 LOST 会被记成我方输）。
                # Entity 常是玩家名（Entity=skyjing#51974），没有 controller；
                # 本局日志两个 pid 甚至指同一个实体、controller 都是我方，
                # 只看 controller 就把「对面认输」记成我方输。按名字反查才对。
                pid = self._name_player.get(ref.get("name")) if ref.get("name") else None
                if pid not in (1, 2):
                    pid = e.controller if e.controller in (1, 2) else None
                if pid is not None:
                    # 认输的是对方 -> 我方赢；掉线没有明确胜负，不绑 winner
                    self.winner = (pid if val == 4 else
                                   3 - pid if val in (3, 7) else None)
                if self.winner is not None and self.our_id is not None:
                    won = self.winner == self.our_id
                else:
                    won = val == 4
                self._note("对局结束：" + ("胜利" if won else "失败" if val in (3, 4, 7) else "平局"))
        elif tag == T_TURN and isinstance(val, int):
            # 新回合：所有随从的攻击机会恢复
            self.attacked_this_turn = set()
            # TURN 只在 GameEntity(1) 上是「总回合数」；玩家实体上也有这个 tag，
            # 含义不同（那个玩家的第几个回合），读错会把回合数搞乱。
            if eid == 1 and val != self.turn:
                self.turn = val
                self._drawn_this_turn.clear()   # 误炸「快枪」只认本回合抽到的牌
                # 新回合开始就清掉结束阶段：日志缺下一条 STEP 时，
                # 不能让界面一直挂着「回合已结束」、把后面的建议全屏蔽。
                self.turn_ending = False
                self._note(f"第 {val} 回合")
            elif self.turn == 0:
                self.turn = val
        elif tag == T_DAMAGE and eid and self._shadowleaf_pending:
            # 影叶入侵存瓶：紧随其后的伤害事件给出实际伤害，溢出＝10−实际伤害
            caster = 3 - e.controller if e.controller in (1, 2) else None
            pid = caster if caster in self._shadowleaf_pending else None
            if pid is None and len(self._shadowleaf_pending) == 1:
                pid = next(iter(self._shadowleaf_pending))
            if pid is not None:
                actual = _int(val)
                if actual is None:
                    # 伤害值读不到时按目标血量兜底，别把溢出算成满 10
                    actual = min(10, e.health or 10)
                self.shadowleaf_bottle[pid] = max(0, 10 - actual)
                self._shadowleaf_pending.pop(pid, None)
        elif tag == T_CORPSES and eid == self.player_ids.get(self.our_id):
            # 玩家实体上的 CORPSES 标签：残骸遍野按本局残骸数算伤害
            self.corpses = max(0, _int(val) or 0)
        elif tag == T_CURRENT_PLAYER:
            # 两种日志方言都要认：
            #   老式：GameEntity 上直接写 player_id（value=2 表示轮到玩家 2）
            #   新式：玩家实体上是布尔标记（value=1 表示「轮到他」，0 表示回合结束）
            # 注意：这里**不能**用来判断「留牌结束」——留牌阶段也会置位。
            if not isinstance(val, int):
                pass
            elif eid == 1 and val in (1, 2):
                if val != self.turn_owner:
                    self.turn_owner = val
                    self._wake_up(val)
            elif val == 1:
                pid = pid_from_name or (e.controller if e.controller in (1, 2) else None)
                if pid is None and self.our_id is not None:
                    # 名字没绑上也能判：回合是严格交替的，谁不是上一个就轮到谁。
                    # 否则对手的名字没绑定时，这个事件被丢掉，turn_owner 会永远
                    # 停在「我方」，界面就会一直说「我的回合」。
                    if self.turn_owner in (1, 2):
                        pid = 3 - self.turn_owner
                    elif self.turn:
                        pid = 1 if self.turn % 2 == 1 else 2
                if pid and pid != self.turn_owner:
                    # 两条管线会把同一事件各打一遍：上一回合「我方回合开始」的
                    # 副本可能在新回合开始之后才到，直接把回合权翻回上一个人。
                    # 用「当前回合号 + 先手」算出的应有归属做交叉校验，不符就丢掉。
                    expected = None
                    if self.first_player in (1, 2) and self.turn:
                        expected = (self.first_player if self.turn % 2 == 1
                                    else 3 - self.first_player)
                    if expected is not None and pid != expected:
                        return
                    self.turn_owner = pid
                    self._wake_up(pid)
            elif val == 0 and pid_from_name and self.turn_owner == pid_from_name:
                self.turn_owner = None
        elif tag == "NUM_CARDS_DRAWN_THIS_TURN" and eid:
            try:
                val_i = int(val)
            except (TypeError, ValueError):
                val_i = None
            # 双方都有这个计数器，必须分开记；controller 拿不到时不猜。
            ctrl = e.controller if e.controller in (1, 2) else None
            if val_i is not None and ctrl is not None:
                mine = ctrl == self.our_id or eid == self.player_ids.get(self.our_id)
                bucket = "our" if mine else "opp"
                # GameState / PowerTaskList 会把同一次抽牌各打一遍，中间还夹
                # 1 → 0 → 1 的回落。按 (方, 回合, value) 幂等：同一个 value
                # 只累加一次，增量取本回合已见过的最大值，不靠回落判新段。
                seen = self._draw_seen.setdefault(bucket, {}).setdefault(
                    self.turn, set())
                if val_i not in seen:
                    seen_max = max(seen) if seen else 0
                    seen.add(val_i)
                    delta = max(0, val_i - seen_max)
                    # 一副牌只有 deck_size 张：重复计数再怎么漏，也不能把
                    # 抽牌数顶到超过卡组（疲劳为 0 时尤其明显）。
                    if mine:
                        self.our_drawn = min(self.deck_size, self.our_drawn + delta)
                    else:
                        # 真标签到了就丢掉粗估，不能拿假数当起点继续累加
                        if self._opp_drawn_estimated:
                            self.opp_drawn = 0
                            self._opp_drawn_estimated = False
                        self.opp_drawn = min(self.deck_size, self.opp_drawn + delta)
        elif tag == "EXHAUSTED" and eid:
            if e.zone == ZONE_PLAY and _int(val) == 1:
                self.attacked_this_turn.add(eid)
            elif _int(val) == 0:
                self.attacked_this_turn.discard(eid)
        elif tag == "DORMANT" and eid:
            if isinstance(val, int) and val == 0:
                self.woke_turn[eid] = self.turn
        elif tag == "ZONE_POSITION" and eid:
            # 场面/手牌的从左到右顺序，客户端用这个标签维护
            if isinstance(val, int):
                e2 = self.entities.get(eid)
                if e2 is not None:
                    e2.zone_pos = val
        elif tag == "MULLIGAN_STATE":
            # INPUT/DEALING/WAITING/DONE —— DONE 才是「留牌结束」的真信号
            text = str(val).upper()
            if text == "DONE":
                if not self.mulligan_done:
                    self.mulligan_done = True
                    self.phase = "playing"
                    self._note("留牌结束")
                    self._finalize_mulligan()   # SendChoices 之后才可靠，PLAY 时再兜一次
            elif text in ("INPUT", "DEALING", "WAITING") and not self.mulligan_done:
                self.phase = "mulligan"
        elif tag == "FIRST_PLAYER" and isinstance(val, int) and name:
            # 客户端明确告诉我们谁先手（按名字），等这个名字绑上玩家后即可确定
            self._first_player_name = name
            self._infer_first_from_name()
        elif tag == T_CONTROLLER and isinstance(val, int):
            e.controller = val
            # controller 是后到的（裸 tag 里 ZONE 常排在 CONTROLLER 前面），
            # 补上这时才能归属的牌库实体
            if e.zone == ZONE_DECK:
                self._deck_collect(e, e.zone)
            self._track_visibility(e)
        elif tag == T_HERO_ENTITY and isinstance(val, int):
            if e.controller:
                self._hero_entities[e.controller] = val

    def _deck_collect(self, e: Entity, prev_zone: int) -> None:
        """把实体记进「初始牌库」集合（牌库数 = 集合里 zone 还是 DECK 的个数）。

        - 封口（留牌结束/第 1 回合开始）前，「凭空出现在 DECK」的都是卡组里的牌；
        - 封口后再创建、自带 zone=DECK 的实体是对局中生成的牌，不在卡组里
          （修 bug 前实测会虚高到 31/34）；
        - 从真实区域（手牌/场面/备用区）TAG_CHANGE 进 DECK 的照收：那是真·洗入牌库。
        """
        ctrl = e.controller
        if ctrl not in (1, 2):
            return
        ids = self._deck_ids.setdefault(ctrl, set())
        if e.id in ids:
            return
        sealed = self.mulligan_done or self.turn >= 1
        if sealed and prev_zone in (0, ZONE_DECK):
            # 封口后「生成时直接 zone=DECK」的实体分两种：带 card_id 的是洗入
            # 牌库的真实牌（如炸弹/疫病/洗入的衍生物），空 CardID 的只是客户端
            # 凭空造的占位实体（实测会虚高到 31/34），不能算进牌库。
            if not e.card_id:
                return
        ids.add(e.id)

    def _effect_text(self, card_id: str | None) -> tuple[str, bool]:
        """把一张牌的效果说成人话；known=False 表示引擎看不懂。"""
        card = self.cards.get(card_id) if (self.cards and card_id) else None
        if card is None:
            return "", False
        eff = parse_effect(card)
        parts: list[str] = []
        if eff.destroy:
            parts.append("消灭随从" if eff.scope != "all_minions" else "消灭所有随从")
        if eff.damage:
            where = {"enemy_minions": "敌方随从", "all_minions": "所有随从",
                     "enemy_all": "所有敌人", "enemy_hero": "敌方英雄",
                     "random_enemy": "随机敌人"}.get(eff.scope, "目标")
            parts.append(f"{eff.damage}点伤害→{where}")
        if eff.heal:
            parts.append(f"恢复{eff.heal}")
        if eff.buff_atk or eff.buff_hp:
            parts.append(f"+{eff.buff_atk}/+{eff.buff_hp}")
        if eff.draw:
            parts.append(f"抽{eff.draw}张")
        if eff.summon_atk:
            parts.append(f"召唤{eff.summon_atk}/{eff.summon_hp}")
        if eff.freeze:
            parts.append("冻结")
        if eff.mana:
            parts.append(f"获得{eff.mana}费")
        if eff.armor:
            parts.append(f"+{eff.armor}护甲")
        if eff.discover:
            parts.append("发现")
        if parts:
            return " · ".join(parts), True
        if card.is_minion:
            kw = card.keyword_cn
            return (f"{card.atk}/{card.health}" + (f" {kw}" if kw else "")), True
        return "效果未建模", False

    def _infer_first_player(self) -> None:
        if self.first_player is not None or self.our_id is None:
            return
        hand_ids = [e.card_id for e in self.entities.values()
                    if e.controller == self.our_id and e.zone == ZONE_HAND and e.card_id]
        if "GAME_005" not in hand_ids and self.turn >= 3:
            pe = self.player_entity(self.our_id)
            # 读上限而不是剩余：RESOURCES 花掉后会偏低，把手牌打空就误判成后手
            crystals = _int(pe.tags.get(T_MAXRESOURCES)) if pe is not None else None
            if crystals is not None:
                # 第 N 回合：先手法力上限 (N+1)//2，后手 N//2
                if crystals >= (self.turn + 1) // 2:
                    self.first_player = self.our_id
                elif crystals <= self.turn // 2:
                    self.first_player = 3 - self.our_id
                if self.first_player:
                    self._bind_pending_names()
                return
        if "GAME_005" not in hand_ids:
            # 没有币不能断定自己先手：币可能只是还没揭示出来。
            # 真正的先手以日志里的 FIRST_PLAYER 为准（见 _bind_by_action）。
            return
        self.first_player = 3 - self.our_id          # 后手才有幸运币
        self._bind_pending_names()

    def _infer_first_from_name(self) -> None:
        """FIRST_PLAYER 给了名字：自己的名字绑好后，先手是不是我就确定了。

        比数水晶可靠得多：水晶法要等到第 3 回合，而且算错会把整局回合反过来。
        """
        if self.first_player is not None or not self._first_player_name:
            return
        mine = [n for n, pid in self._name_player.items() if pid == self.our_id]
        if not mine:
            return
        self.first_player = (self.our_id if self._first_player_name in mine
                             else self.opp_id)

    def _bind_by_action(self, pid: int) -> None:
        """用「刚刚轮到的人打出了一张牌」反推名字 → 玩家。

        日志里玩家实体只按名字引用，没有任何一行同时给出名字和编号，
        所以只能靠行为推断：CURRENT_PLAYER=1 之后第一个出牌的人就是他。
        """
        name = self._last_cp_name
        if not name or name in self._name_player or pid not in (1, 2):
            self._last_cp_name = None
            return
        self._name_player[name] = pid
        self._last_cp_name = None
        if self._first_player_name and self._first_player_name == name:
            self.first_player = pid
            self._bind_pending_names()
        elif self._first_player_name and name != self._first_player_name:
            other = 3 - pid
            if self._first_player_name not in self._name_player:
                self._name_player[self._first_player_name] = other
                self.first_player = other
                self._bind_pending_names()

    def _fix_our_id_by_name(self) -> None:
        """名字绑好后校正「谁是我」：只有战网 ID（带 #）的那个才是玩家本人。

        GameAccountId 在练习/对人机时并不可靠（实测会把两边都给出非零值，
        甚至先给对手），但名字一定能区分：'军文武#5142' vs 'UNKNOWN'/'旅店老板'。
        """
        # 谁的手牌能看到具体牌，谁就是我方（对手手牌没有 card_id）
        visible = {1: 0, 2: 0}
        for e in self.entities.values():
            if getattr(e, "zone", None) == ZONE_HAND and getattr(e, "card_id", None):
                ctrl = getattr(e, "controller", None)
                if ctrl in (1, 2):
                    visible[ctrl] += 1
        only = [p for p, n in visible.items() if n > 0 and visible[3 - p] == 0]
        if len(only) != 1:
            return
        pid = only[0]
        # 只有「当前认定的我方手牌一张都看不到」时才翻，避免对手回合来回跳
        if visible.get(self.our_id, 0) > 0:
            return
        # 一旦按可见手牌定过身份，就不再翻：中途翻面会让建议忽有忽无
        if getattr(self, "_id_by_hand_done", False):
            return
        if self.our_id != pid:
            self.our_id, self.opp_id = pid, 3 - pid
            self._id_by_hand_done = True
            self._note(f"按可见手牌校正：我方是玩家 {pid}")

    def _bind_pending_names(self) -> None:
        """先手确定后，把之前没认出来的名字按出场顺序绑上。"""
        self._fix_our_id_by_name()
        if self.first_player not in (1, 2):
            return
        if not self._first_player_name or self._first_player_name not in self._name_player:
            return          # 先手是谁还不知道，别按出场顺序猜（容易把两个人绑反）
        order = [self.first_player, 3 - self.first_player]
        for name in self._pending_names:
            if name in self._name_player:
                continue
            for pid in order:
                if pid not in self._name_player.values():
                    self._name_player[name] = pid
                    self._note(f"识别玩家：{name} = 玩家{pid}")
                    break
        # 名字绑好后，用先手规则把当前回合归属修正过来
        if self.turn and self.turn_owner is None:
            self.turn_owner = (self.first_player if self.turn % 2 == 1
                               else 3 - self.first_player)

    def _wake_up(self, pid: int) -> None:
        """该玩家回合开始：他的随从解除疲劳、攻击次数清零。

        客户端不一定补发 EXHAUSTED=0，如果只认「置 1」不认「清 0」，
        随从会永远处于疲劳状态 —— 表现就是「明明能攻击，却算不出斩杀」。
        """
        for e in self.entities.values():
            if e.controller == pid and e.zone == ZONE_PLAY:
                e.tags["EXHAUSTED"] = 0
                e.tags[T_ATTACKS_THIS_TURN] = 0

    def _push_feed(self, who: str, card_id: str | None, name: str, eid: int | None = None) -> bool:
        """记录一次出牌，并去掉重复。

        GameState.DebugPrintPower 和 PowerTaskList.DebugPrintPower 会把同一次
        出牌各打印一遍，直接 append 就会看到「对面出牌统计两次」。
        """
        key = (who, eid) if eid is not None else (who, hash(card_id or name))
        if key in self._fed:
            return False        # 同一张牌（同一实体）只算一次；
                                # 回手后再打会被 ZONE=HAND 清掉记录，那时才重新计数
        self._fed[key] = self.turn
        summary, known = self._effect_text(card_id)
        self.feed.append({"turn": self.turn, "who": who, "card_id": card_id, "eid": eid,
                          "name": name, "summary": summary, "known": known})
        if not known and name not in self.unmodelled:
            self.unmodelled.append(name)
        return True

    def _is_not_a_card_play(self, card_id: str | None) -> bool:
        """英雄、英雄技能、附魔都不是用户「打出的牌」，不能进流水/出牌记录。"""
        card = self.cards.get(card_id) if (self.cards and card_id) else None
        if card is None:
            return False
        return card.type in ("ENCHANTMENT", "HERO", "HERO_POWER") or (card_id or "").upper().startswith("HERO_")

    def _note_deck_move(self, e: Entity, prev: int, new: int,
                        card_id: str | None = None) -> None:
        """按卡名记实体进出牌库，供剩余明细倒推；回库不减成负数。
        card_id 兜底：换牌回库时 HIDE_ENTITY 已抹掉实体 id，但事件引用里还带着。"""
        cid = e.card_id or card_id
        if e.controller != self.our_id or not cid:
            return
        if prev == ZONE_DECK and new != ZONE_DECK:
            self.our_left_deck[cid] += 1
        elif prev != ZONE_DECK and new == ZONE_DECK:
            self.our_left_deck[cid] = max(0, self.our_left_deck[cid] - 1)

    def _on_zone_change(self, e: Entity, prev: int, new: int) -> None:
        self._track_visibility(e)
        if prev == ZONE_DECK and new == ZONE_HAND and e.controller == self.our_id:
            self._drawn_this_turn.add(e.id)   # 误炸「快枪」：本回合抽到的牌
        if e.controller == self.our_id and new == ZONE_HAND:
            self._infer_first_player()
        # 任务牌/奥秘从手牌直接进 SECRET 区，不进 PLAY，也是一次真实出牌
        is_play = (new == ZONE_PLAY and e.zone != prev) or (new == ZONE_SECRET and prev == ZONE_HAND)
        if new in (ZONE_PLAY, ZONE_SECRET):
            self._left_hand.add(e.id)
        if new == ZONE_PLAY:
            self._ever_board.add(e.id)
        elif new == ZONE_HAND:
            self._left_hand.discard(e.id)
            if e.controller in (self.our_id, self.opp_id):
                self._fed.pop(("our" if e.controller == self.our_id else "opp", e.id), None)
        if is_play and self._is_not_a_card_play(e.card_id):
            return          # 英雄/技能/附魔不是「打出的牌」
        if new != ZONE_PLAY:
            e.zone_pos = None      # 离场就清掉位置，避免下次入场时带着旧位置
        if is_play:
            self.played_turn[e.id] = self.turn
            card = self.cards.get(e.card_id) if self.cards else None
            # 虫群溢出存瓶按出牌前的场上随从数算：召唤随从是后续事件，此刻还没进场
            if e.card_id == "WW_052":
                pid = e.controller
                pre = sum(1 for x in self.entities.values()
                          if x.id != 1 and x.controller == pid and self._is_minion(x))
                self.glowfly_bottle[pid] = 10 - min(10, max(0, 7 - pre))
            elif e.card_id == "WW_052t2":
                self.glowfly_bottle[e.controller] = 0
            # 影叶入侵：等紧随其后的伤害事件算溢出存瓶；瓶子打出即清零
            elif e.card_id == "WW_393":
                self._shadowleaf_pending[e.controller] = 10
            elif e.card_id == "WW_393t":
                self.shadowleaf_bottle[e.controller] = 0
            counted = False
            if e.controller == self.opp_id:
                self.opp_plays[self.turn] = self.opp_plays.get(self.turn, 0) + 1
                self._bind_by_action(e.controller)
                name = self._name(e.card_id)
                if name:
                    if self._push_feed("opp", e.card_id, name, e.id):
                        counted = True
                        # 衍生物（召唤出来的随从、幸运币）不在对手卡组里，不能进
                        # revealed —— 否则学出来的原型会变成「40 张的卡组」，
                        # 而且靠「牌多所以解释得多」赢下覆盖率比较。
                        # 判据复用 cards.is_token，和预测侧口径保持一致。
                        if not (self.cards and self.cards.is_token(e.card_id)):
                            if e.card_id not in self.revealed_opp_order:
                                self.revealed_opp_order.append(e.card_id or "?")
                                self.revealed_turns[e.card_id or "?"] = self.turn
                        # 一张兆示牌算一次，衍生随从的发现费用按次数升档
                        if card and "兆示" in (card.text or ""):
                            self.zhaoshi["opp"] += 1
                        self._note(f"对手打出 {name}")
            elif e.controller == self.our_id:
                self._bind_by_action(e.controller)
                name = self._name(e.card_id)
                if name:
                    if self._push_feed("our", e.card_id, name, e.id):
                        counted = True
                        self._note(f"我方打出 {name}")
                        if e.card_id:
                            self.our_played.append(e.card_id)
                            self.turn_actions.setdefault(self.turn, []).append(f"打出 {name}")
                            # 一张兆示牌算一次，衍生随从的发现费用按次数升档
                            if card and "兆示" in (card.text or ""):
                                self.zhaoshi["our"] += 1
            if counted:
                # 符文按出牌方分别累计：双方戈霍恩都按本方已打出的鲜血符文加成
                runes = (card.rune_cost or {}) if card else {}
                counts = {k: _norm_cost(runes.get(k)) for k in ("blood", "frost", "unholy")}
                if any(counts.values()):
                    if e.controller == self.our_id:
                        target = self.runes_played
                        self.last_rune = dict(runes)
                    else:
                        target = self.opp_runes_played
                    for k, n in counts.items():
                        target[k] += n
                if e.controller == self.our_id:
                    # 按实付费计数：减费后 2 费才算，原始 2 费但被减到 1 的不算
                    cost = _int(e.tags.get(T_COST))
                    if cost is None:
                        cost = card.cost if card is not None else None
                    if cost == 2:
                        self.two_cost_played += 1
        elif new == ZONE_GRAVE:
            if e.controller == self.opp_id:
                self._track_visibility(e)

    def _on_choice_sent(self, ev: pl.Event) -> None:
        """玩家提交的选择。克苏恩四技能只在这里能知道「到底选了哪个」。"""
        # 不管是谁触发的，用掉一个技能就记一次：
        # 这样本体触发时「四个技能各用过一次」才可能成立，从而翻四倍。
        # （触发者本身是不是本体，只影响「这一次是否翻倍」，不影响计数）
        for ref in ev.data.get("refs") or []:
            cid = ref.get("card_id") or ""
            card = self.cards.get(cid) if (self.cards and cid) else None
            name = card.name if card else ""
            if name in self.CTHUN_SKILLS:
                self.cthun_used.add(name)
        if self._mulligan_pending and self._mulligans:
            # SendChoices 每个保留实体一行；按 player 归到对应那家的留牌结果，
            # 别把对手的保留也塞进我方（更不能每行覆盖一次只剩最后一张）。
            for r in ev.data.get("refs") or []:
                pid = r.get("controller")
                entry = self._mulligans.get(pid) if pid in self._mulligans else self.mulligan
                if not entry or not r.get("card_id"):
                    continue
                if all(k.get("eid") != r.get("id") for k in entry.get("kept") or []):
                    entry.setdefault("kept", []).append({
                        "id": r.get("card_id"),
                        "name": self._name(r.get("card_id")) or r.get("card_id"),
                        "eid": r.get("id"),
                    })

    def _record_choice_pick(self, ev: pl.Event) -> None:
        """记下发现/抉择最终选中了哪个，局末和当时的选项一起摆出来。"""
        options = self.choice.get("options") or []
        picked = []
        for ref in ev.data.get("refs") or []:
            for opt in options:
                if opt.get("eid") == ref.get("id") or (
                        ref.get("card_id") and opt.get("id") == ref.get("card_id")):
                    if opt not in picked:
                        picked.append(opt)
                    break
        if not picked:
            return
        src = self._choice_source or {}
        self.choice_picks.append({
            "turn": self.turn,
            "source": self._name(src.get("card_id")) or "",
            "options": [dict(o) for o in options],
            "picked": [dict(o) for o in picked],
        })

    def _on_choices(self, ev: pl.Event) -> None:
        """发现/抉择/弃牌：记录待选选项。MULLIGAN 由留牌模块单独处理。"""
        d = ev.data
        # 选择块里同时有「谁在选」和「选项属于哪个玩家」——
        # 这是日志里唯一能直接把名字和编号对上号的地方（留牌时就有）
        pname = d.get("player_name")
        if pname:
            self._choice_player_name = pname      # 选项行本身没有 Player=，要沿用上一行
        refs = d.get("refs") or []
        # 「UNKNOWN HUMAN PLAYER」这类占位名不是玩家，绑上去会占掉另一个编号，
        # 让「新名字只能是另一个人」的推断失效，后面真正的名字只能靠猜
        # （实测两个名字都指向玩家 1，整局我方/对方回合判反）。真战网 ID 一定带 #。
        if (refs and self._choice_player_name and "#" in self._choice_player_name
                and self._choice_player_name not in self._name_player):
            ctrls = [r.get("controller") for r in refs if r.get("controller") in (1, 2)]
            if ctrls and len(set(ctrls)) == 1:
                pid = ctrls[0]
                self._name_player[self._choice_player_name] = pid
                self._note(f"识别玩家：{self._choice_player_name} = 玩家{pid}")
                if self._first_player_name == self._choice_player_name:
                    self.first_player = pid
                elif self._first_player_name and self._first_player_name not in self._name_player:
                    self._name_player[self._first_player_name] = 3 - pid
                    self.first_player = 3 - pid
                self._bind_pending_names()

        if d.get("source"):
            self._choice_source = d["source"]

        ctype = d.get("choice_type")
        if ctype == "MULLIGAN":
            # 头行只有 ChoiceType，起手牌实体在后面的 Entities[] 行里逐条补进来
            pid = d.get("entity")
            self._mulligans[pid] = {"hand": [], "kept": []}
            self.mulligan = self._mulligans[pid]
            self._mulligan_pending = True
            self._mulligan_collecting = True
            return
        if self._mulligan_collecting and not ctype:
            hand = self.mulligan.setdefault("hand", [])
            for r in refs:
                eid = r.get("id")
                if eid is not None and all(h.get("eid") != eid for h in hand):
                    hand.append({"eid": eid})
            return
        if ctype:
            self._mulligan_pending = False
            self._mulligan_collecting = False
            self.choice = {"type": ctype, "min": d.get("min") or 1,
                           "max": d.get("max") or 1, "options": []}
        if self.choice is None:
            return
        # 选项候选：优先用「备用区/手牌」里的实体。
        # 打出触发牌时，那张牌自己也在 PLAY 区并被客户端列进来 —— 它不是选项。
        cand = [r for r in refs
                if r.get("card_id") and r.get("zone") in (ZONE_SETASIDE, ZONE_HAND)]
        if not cand:
            cand = [r for r in refs
                    if r.get("card_id") and r.get("zone") == ZONE_PLAY]
        src_id = (self._choice_source or {}).get("id")
        for ref in cand:
            # 触发源自己（本体）会被客户端列进选项里，它不是可选项
            if src_id and ref.get("id") == src_id:
                continue
            cid = ref.get("card_id")
            entry = {"id": cid, "name": self._name(cid), "eid": ref.get("id")}
            if all(o["eid"] != entry["eid"] for o in self.choice["options"]):
                self.choice["options"].append(entry)

    def _sync_ref(self, ref: dict[str, Any]) -> None:
        """把一行里看到的实体引用同步进状态（选择/目标行的 zone、cardId 是权威的）。"""
        eid = ref.get("id")
        if not eid:
            return
        e = self._entity(eid)
        if ref.get("card_id"):
            e.card_id = ref["card_id"]
        if ref.get("controller") is not None:
            e.controller = _int(ref["controller"])
        zone = ref.get("zone")
        # 引用行里的 zone 可能是旧快照（比如选择/目标行引用的是打牌前的手牌），
        # 已经离手的牌不许被它拉回手牌 —— 否则建议会一直让你打一张已经打出去的牌。
        if isinstance(zone, int) and zone == ZONE_HAND and eid in self._left_hand:
            return
        if isinstance(zone, int) and zone != e.zone:
            prev = e.zone
            e.zone = zone
            e.tags[T_ZONE] = zone
            self._note_deck_move(e, prev, zone)
            self._on_zone_change(e, prev, zone)
        if ref.get("zone_pos") is not None:
            e.zone_pos = _int(ref["zone_pos"])
        self._track_visibility(e)

    def _on_block_start(self, ev: pl.Event) -> None:
        d = ev.data
        # 出牌/攻击/英雄技能都会开 block；block 的实体引用里带 controller，
        # 正好可以把「刚才 CURRENT_PLAYER=1 的那个名字」绑定到玩家上。
        ctrl = (d.get("ref") or {}).get("controller")
        if ctrl in (1, 2):
            self._bind_by_action(int(ctrl))
        eid = d.get("entity")
        e = self.entities.get(eid) if eid else None
        if d.get("type") == "PLAY" and not self.mulligan_done:
            self.mulligan_done = True
            self.phase = "playing"
        if d.get("type") == "PLAY":
            self._finalize_mulligan()
        if e is not None and d.get("type") == "PLAY":
            self._track_visibility(e)
        if d.get("type") == "POWER" and ctrl == self.our_id:
            self._record_hero_power(d)

    def _finalize_mulligan(self) -> None:
        """选出我方那家、把起手 eid 解析成牌；SendChoices 没给保留时按手牌区兜底。"""
        if not self._mulligans:
            return
        chosen = self._mulligans.get(self.our_id)
        if chosen is None or not chosen.get("kept"):
            # our_id 还没认出来/认错：用「保留的牌里有没有我方手牌」认领
            for entry in self._mulligans.values():
                ids = {k.get("id") for k in entry.get("kept") or []}
                if ids & set(self.our_hand_ids) or (ids and not (chosen or {}).get("kept")):
                    chosen = entry
                    break
        if chosen is None:
            chosen = next(iter(self._mulligans.values()))
        hand = []
        for h in chosen.get("hand") or []:
            e = self.entities.get(h.get("eid"))
            cid = h.get("id") or (e.card_id if e is not None else None)
            if cid:
                hand.append({"id": cid, "name": self._name(cid) or cid,
                             "eid": h.get("eid")})
            else:
                # 起手被换掉的暗牌当时没有 cardId；先占位，收局时再补名字
                hand.append({"id": None, "name": None, "eid": h.get("eid")})
        chosen["hand"] = hand
        if not chosen.get("kept"):
            chosen["kept"] = [dict(h) for h in hand
                              if h.get("eid") is not None
                              and self.entities.get(h["eid"]) is not None
                              and self.entities[h["eid"]].zone == ZONE_HAND]
        self.mulligan = chosen

    def _record_hero_power(self, d: dict[str, Any]) -> None:
        """英雄技能也记进本回合动作：复盘要能看出「1 点伤害点 2/5」。"""
        src = d.get("ref") or {}
        cid = src.get("card_id")
        card = self.cards.get(cid) if (self.cards and cid) else None
        if card is None or card.type != "HERO_POWER":
            return          # 战吼/法术的 POWER 块不是英雄技能
        key = (self.turn, cid, (d.get("target_ref") or {}).get("id"))
        if key in self._hero_fed:
            return          # 同一次技能 GameState / PowerTaskList 各打一遍
        self._hero_fed.add(key)
        tref = d.get("target_ref") or {}
        tgt = self.entities.get(tref.get("id")) if tref.get("id") else None
        tname = self._name(tref.get("card_id")) if tref.get("card_id") else ""
        if tname:
            self.turn_actions.setdefault(self.turn, []).append(f"英雄技能 {tname}")
        else:
            # 加甲/抽牌这类无目标技能没有 target_ref，也要记下打出了什么
            self.turn_actions.setdefault(self.turn, []).append(
                f"英雄技能 {self._name(cid) or '英雄技能'}")
        if tgt is None:
            return
        tgt_card = self.cards.get(tgt.card_id) if (self.cards and tgt.card_id) else None
        self.turn_hero_targets.setdefault(self.turn, []).append({
            "card_id": cid or "",
            "damage": int(parse_effect(card).damage),
            "target_name": tname or self._name(tgt.card_id) or "",
            "target_hp": int(tgt.health or 0),
            # 打脸不是浪费：复盘规则只该抓「点高血随从」
            "target_is_hero": bool(tgt_card is not None and tgt_card.type == "HERO"),
        })

    def _track_visibility(self, e: Entity) -> None:
        if not e.card_id:
            return
        if not self._our_id_locked and e.zone == ZONE_HAND:
            # 起手时只有自己的手牌是可见的 —— 用这一点判断谁是「我们」
            if e.controller:
                self.our_id = e.controller
                self.opp_id = 3 - e.controller
                self._our_id_locked = True
        if e.controller == self.our_id and e.zone == ZONE_HAND and e.card_id not in self.our_hand_ids:
            self.our_hand_ids.append(e.card_id)
        if e.controller == self.our_id and e.zone == ZONE_DECK and e.card_id not in self.our_deck_ids:
            self.our_deck_ids.append(e.card_id)
        if e.controller == self.our_id and e.zone == ZONE_HAND:
            # 手牌一出现就尝试判定先手（开局 dump 走的是 FULL_ENTITY，
            # 不经过 _on_zone_change，所以这里也要触发）
            self._infer_first_player()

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

    CTHUN_SKILLS = ("克苏恩的愤怒", "克苏恩的领域", "克苏恩的凝视", "克苏恩的仆从")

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

    def snapshot(self) -> dict[str, Any]:
        # 视图和 advisor 必须看到同一套身份：sides() 会校正，snapshot() 以前不会
        self._fix_our_id_by_name()
        return {
            "phase": self.phase,
            "turn": self.turn,
            # 日志里 turn_owner 经常是 None，直接比它会把「我方回合」判成对方回合
            "is_our_turn": self.effective_turn_owner() == self.our_id,
            "playstate": self.playstate,
            "our_id": self.our_id,
            "opp_id": self.opp_id,
            "our": self._side(self.our_id).as_dict(),
            "opp": self._side(self.opp_id).as_dict(),
            "revealed_opp": list(self.revealed_opp_order),
            "feed": list(self.feed)[-10:],
            "log": list(self.log)[-6:],
            "game_over": self.game_over,
        }

    def summary(self) -> str:
        ours, opp = self._side(self.our_id), self._side(self.opp_id)
        mine = self.effective_turn_owner() == self.our_id
        return (
            f"T{self.turn} {'我方' if mine else '对方'}回合 | "
            f"我方 {ours.class_cn} {ours.health}+{ours.armor} ({len(ours.board)}随从, {ours.hand_count}手牌) vs "
            f"对方 {opp.class_cn} {opp.health}+{opp.armor} ({len(opp.board)}随从, {opp.hand_count}手牌)"
        )

    def _note(self, text: str) -> None:
        self.log.append(text)

def replay_log_text(text: str, cards: CardDB | None = None) -> GameState:
    """把一整段日志跑成最终状态（离线复盘/测试用）。"""
    st = GameState(cards)
    st.apply_many(pl.parse_text(text))
    return st

