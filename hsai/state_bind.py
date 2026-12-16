"""玩家身份绑定：从日志里的名字与动作反推我方 / 先手是几号玩家。

单独成文件：这组只写 player_ids / our_id / first_player 等绑定字段，
和事件解析、对外视图的风险互不牵连。
"""

from __future__ import annotations

from .state_types import T_MAXRESOURCES, ZONE_HAND, _int


class StateBindMixin:
    """名字 / 动作 → 玩家 id 的绑定行为。 GameState 继承它。"""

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
