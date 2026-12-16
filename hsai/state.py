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

# 成组行为拆进三个 mixin；门面只留协调者与状态持有者（reset 一次性写全部属性）。
from .state_parse import StateParseMixin
from .state_bind import StateBindMixin
from .state_view import StateViewMixin, _attacks_limit


class GameState(StateParseMixin, StateBindMixin, StateViewMixin):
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

    @property
    def create_ts(self) -> str:
        """本局 CREATE_GAME 的时间戳（HH:MM:SS.frac），供按开局时间挑卡组。"""
        return self._create_ts or ""

    CTHUN_SKILLS = ("克苏恩的愤怒", "克苏恩的领域", "克苏恩的凝视", "克苏恩的仆从")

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
