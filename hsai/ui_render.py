"""主渲染与分区渲染：建议 / 对战信息 / 牌库剩余 / 预判 / 权重 / 留牌。

顺序按用户拍板的优先级：要动手的块摊开置顶，参考性的块默认折叠靠后。
"""

from __future__ import annotations

import re
import tkinter as tk

from typing import Any

from .cards import CLASS_CN, MECHANIC_CN, RARITY_CN, TYPE_CN, Card
from .card_score import AXES, score_card
from .state_types import _clean_text
from .ui_text import HUD_ROWS, _weight_summary, hud_extra, hud_table
from .ui_theme import (
    ADVICE_VISIBLE_ROWS, BG, BLUE, BORDER, DECK_VISIBLE_ROWS, FONT, GOLD,
    GREEN, MULL_COUNT, MUTED, PANEL, PANEL_HI, RARITY_COLOR, RARITY_EDGE, RED, RED_HI, TEXT,
    TEXT_SOFT, TYPE_COLOR, YELLOW,
)

# 详情里补的中文名，日志/卡库只给英文枚举，缺的就用原文，不猜
_RACE_CN = {"BEAST": "野兽", "DEMON": "恶魔", "DRAGON": "龙", "MECH": "机械",
            "MURLOC": "鱼人", "ELEMENTAL": "元素", "UNDEAD": "亡灵", "PIRATE": "海盗",
            "BEASTMECH": "野兽机械", "QUILBOAR": "刺背野猪人", "NAGA": "纳迦"}
_SCHOOL_CN = {"FIRE": "火焰", "FROST": "冰霜", "ARCANE": "奥术", "HOLY": "神圣",
              "SHADOW": "暗影", "NATURE": "自然"}

# 详情窗固定尺寸，先做大：卡面长文用 wraplength 折行，别挤成小字
_TIP_WIDTH = 480
_TIP_HEIGHT = 340


def _num(value: float) -> str:
    return f"{value:g}"


def _wheel_dir(event) -> int:
    """滚轮方向：+1 往下、-1 往上、0 忽略。Windows 看 delta，Linux 看 Button num。"""
    num = getattr(event, "num", 0) or 0
    if num == 4:
        return -1
    if num == 5:
        return 1
    delta = getattr(event, "delta", 0) or 0
    return (-1 if delta > 0 else 1) if delta else 0


def _deck_tip_lines(card, remaining: int, rate: str, func_tags=()) -> list[str]:
    """牌库行悬停详情：把卡面现成的字段拼成几行，不猜没读到的数据。"""
    lines = [f"{card.name} · {card.cost} 费"]
    cls = CLASS_CN.get(card.card_class, card.card_class or "")
    rarity = RARITY_CN.get(card.rarity, "")
    kind = " · ".join(x for x in (cls, card.type_cn, rarity) if x)
    if kind:
        lines.append(kind)
    if card.is_minion:
        lines.append(f"攻/血 {card.atk}/{card.health}")
        if card.races:
            lines.append("种族 " + "·".join(_RACE_CN.get(r, r) for r in card.races))
    elif card.is_weapon:
        lines.append(f"攻击 {card.atk} / 耐久 {card.durability}")
    if card.spell_school:
        lines.append("派系 " + _SCHOOL_CN.get(card.spell_school, card.spell_school))
    keywords = "·".join(MECHANIC_CN.get(m, m) for m in card.mechanics if m in MECHANIC_CN)
    if keywords:
        lines.append(keywords)
    text = _clean_text(card.text or "")
    if text:
        lines.append(text)
    if func_tags:
        lines.append("功能：" + "·".join(func_tags))
    vec, _ = score_card(card)
    lines.append("维度：" + " · ".join(f"{axis} {_num(vec[axis])}" for axis in AXES))
    lines.append(f"剩余 ×{remaining} · 抽取率 {rate}")
    return lines


class Renderer:
    """主渲染与各分区。Overlay 继承它。"""

    def _bind_wheel_tree(self, widget, handler) -> None:
        # Tk 的滚轮事件不会从子控件冒泡到父 Frame：只绑容器时，鼠标停在
        # 铺满宽度的行 Label 上父级收不到，只有缝隙能滚。行每次重画都会重建，
        # 所以在画完之后把整棵子树都绑一遍（顺带覆盖 Linux 的 Button-4/5）。
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            widget.bind(seq, handler)
        for child in widget.winfo_children():
            self._bind_wheel_tree(child, handler)

    @staticmethod
    def _widget_alive(widget) -> bool:
        """控件还在不在：替身看 _alive，真 Tk 问 winfo_exists。"""
        if widget is None:
            return False
        if hasattr(widget, "_alive"):
            return bool(widget._alive)
        try:
            return bool(widget.winfo_exists())
        except Exception:
            return False

    @staticmethod
    def _prediction_text(pred: dict[str, Any]) -> tuple[str, str]:
        """预判那行的文字与颜色，给常驻 Label 和旧入口共用。"""
        name = pred.get("name") or "未知"
        conf = float(pred.get("confidence") or 0)
        unknown = name in ("未知卡组", "未知") or conf <= 0
        rows: list[tuple[str, float]] = []
        if not unknown:
            rows.append((name, conf))
        for c in pred.get("candidates") or []:
            cname = str(c.get("name") or "")
            if not cname or cname in ("未知卡组", "未知"):
                continue
            if any(cname == n for n, _ in rows):
                continue
            rows.append((cname, float(c.get("confidence") or 0)))
            if len(rows) >= 3:
                break
        # 概率太低的候选列出来只会误导；未识别时也要让玩家看到「最像的三套」
        rows = [(n, p) for n, p in rows if p >= 0.05][:3] or rows[:1]
        shown = "未识别（可能是新卡组）" if unknown else ""
        body = " ｜ ".join(f"{n} {p:.0%}" for n, p in rows)
        if unknown and body:
            text = f"对手预判 · {shown} ｜ {body}"
        elif unknown:
            text = f"对手预判 · {shown}"
        else:
            text = f"对手预判 · {body}"
        # 置信度分级着色：高把握才醒目，低把握退化免得误导
        tone = MUTED if conf < 0.50 else (GOLD if conf >= 0.70 else TEXT)
        return text, tone

    def _build_battle_box(self) -> None:
        """对战信息做成常驻容器：出牌时只改文字，不 destroy 重建，减少闪烁。"""
        box = tk.Frame(self.body, bg=BG)
        card = tk.Frame(box, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        card.pack(fill="x")
        head = tk.Frame(card, bg=PANEL_HI)
        head.pack(fill="x")
        head_inner = tk.Frame(head, bg=PANEL_HI)
        head_inner.pack(fill="x", padx=9, pady=(6, 5))
        mark = tk.Label(head_inner, text="▾ 对战信息", bg=PANEL_HI, fg=GOLD,
                        cursor="hand2", font=(FONT, self.font_size - 1, "bold"), anchor="w")
        mark.pack(side="left")
        mark.bind("<Button-1>", lambda _e: self._toggle_section("对战信息"))
        if hasattr(self, "_fx_targets"):
            self._fx_targets.append((mark, "glow"))
        tk.Frame(card, bg=GOLD, height=1).pack(fill="x")
        inner = tk.Frame(card, bg=PANEL)
        f = (FONT, self.font_size - 1)

        # 竖列表：表头「空 / 我方 / 对方」+ 五行数值。grid 只用在 table 容器内部，
        # 别和 inner 的 pack 混用（同一父容器混两种布局管理器会出错）。
        table = tk.Frame(inner, bg=PANEL)
        table.grid_columnconfigure(0, weight=0)
        table.grid_columnconfigure(1, weight=1)
        table.grid_columnconfigure(2, weight=1)
        head0 = tk.Label(table, text="", bg=PANEL, font=f, width=4, anchor="w")
        head0.grid(row=0, column=0, sticky="w")
        head_our = tk.Label(table, text="我方", bg=PANEL_HI, fg=TEXT, font=f, anchor="center")
        head_our.grid(row=0, column=1, sticky="ew", padx=1)
        head_opp = tk.Label(table, text="对方", bg=PANEL_HI, fg=TEXT, font=f, anchor="center")
        head_opp.grid(row=0, column=2, sticky="ew", padx=1)
        self._hud_heads = (head0, head_our, head_opp)
        self._hud_cells: dict[tuple[str, str], tk.Label] = {}
        for r, row in enumerate(HUD_ROWS, start=1):
            name = tk.Label(table, text=row, bg=PANEL, fg=TEXT_SOFT, font=f,
                            anchor="w", width=4)
            name.grid(row=r, column=0, sticky="w")
            self._hud_cells[(row, "name")] = name
            for c, side in ((1, "our"), (2, "opp")):
                cell = tk.Label(table, text="未知", bg=PANEL, fg=TEXT, font=f, anchor="center")
                cell.grid(row=r, column=c, sticky="ew", padx=1)
                self._hud_cells[(row, side)] = cell

        # 表格下方附加行：奥秘/武器/任务/持续法术 + 对手预判，仍是常驻控件
        self._hud_opp = tk.Label(inner, bg=PANEL, fg=TEXT_SOFT, font=f,
                                 anchor="w", justify="left", wraplength=self.width - 46)
        self._hud_our = tk.Label(inner, bg=PANEL, fg=TEXT_SOFT, font=f,
                                 anchor="w", justify="left", wraplength=self.width - 46)
        self._pred_label = tk.Label(inner, bg=PANEL, fg=MUTED, font=f,
                                    anchor="w", justify="left", wraplength=self.width - 46)
        self._battle_box, self._battle_inner, self._battle_mark = box, inner, mark
        self._hud_table = table

    def _render_battle_info(self, snap: dict[str, Any]) -> None:
        """竖列表（表头 空/我方/对方 + 五行）和附加行都原地更新文字。"""
        if not self._widget_alive(getattr(self, "_battle_box", None)):
            self._build_battle_box()
        # 常驻控件不随 body 重建，字号得自己跟上「字号+/−」
        f = (FONT, self.font_size - 1)
        opp, our = snap.get("opp") or {}, snap.get("our") or {}
        opp_vals, our_vals = hud_table(opp), hud_table(our)
        for row in HUD_ROWS:
            self._hud_cells[(row, "our")].config(text=our_vals[row], font=f)
            self._hud_cells[(row, "opp")].config(text=opp_vals[row], font=f)
            self._hud_cells[(row, "name")].config(font=f)
        for head in self._hud_heads:
            head.config(font=f)
        self._hud_opp.config(text=hud_extra(opp, "对方"), font=f, wraplength=self.width - 46)
        our_extra = hud_extra(our, "我方")
        if snap.get("two_cost_played") is not None:
            # 对手没有实付费用的可靠读数，这行只显示我方
            line = f"2 费牌   {snap['two_cost_played']} 张"
            our_extra = f"{our_extra}\n{line}" if our_extra else line
        self._hud_our.config(text=our_extra, font=f, wraplength=self.width - 46)
        pred = snap.get("prediction") or {}
        folded = "对战信息" in (getattr(self, "_collapsed", ()) or ())
        self._battle_mark.config(text=("▸ " if folded else "▾ ") + "对战信息",
                                 font=(FONT, self.font_size - 1, "bold"))

        # 先 forget 再 pack，把常驻容器挪到本帧的正确位置（留牌建议之后、建议卡之前）。
        self._battle_box.pack_forget()
        self._battle_box.pack(fill="x", pady=(6, 0))
        self._battle_inner.pack_forget()
        if not folded:
            self._battle_inner.pack(fill="x", padx=9, pady=(4, 7))
            self._hud_table.pack(fill="x")
            for label in (self._hud_opp, self._hud_our):
                if label.cget("text"):
                    label.pack(fill="x", pady=1)
                else:
                    label.pack_forget()
            if pred:
                text, tone = self._prediction_text(pred)
                self._pred_label.config(text=text, fg=tone, font=f, wraplength=self.width - 46)
                self._pred_label.pack(fill="x", pady=(2, 0))
            else:
                self._pred_label.pack_forget()

    def _render(self, snap: dict[str, Any]) -> None:
        self._cur_turn = int(snap.get("turn") or 0)

        # 局面一变：作废旧建议，并把这条建议记进 advice_log.jsonl
        sig = (
            snap.get("turn"),
            snap.get("end_turn_seq"),
            ((snap.get("our") or {}).get("mana")),
            tuple(str(c.get("id") or c.get("name")) for c in ((snap.get("our") or {}).get("hand") or [])),
            tuple(str(m.get("id") or m.get("name")) for m in ((snap.get("our") or {}).get("board") or [])),
            tuple(str(o.get("name")) for o in ((snap.get("choice") or {}).get("options") or [])),
        )
        if sig != getattr(self, "_advice_sig", None):
            self._advice_sig = sig
            self._log_advice(snap)
            self._ai_pick = None
            self._pick_gap = 0.0
            self._ai_route = None
            self._ai_text = ""

        self._maybe_effects(snap)
        self._drain_ai_results()
        self._maybe_ai(snap, getattr(self, "_last_state", None))
        panes = getattr(self, "_panes", None)
        deck_data = snap.get("deck") or {}
        deck_sig = self._deck_sig(deck_data)
        rebuild_deck = deck_sig != getattr(self, "_deck_render_sig", None)
        self._deck_render_sig = deck_sig
        mul = snap.get("mulligan") or {}
        mull_sig = self._mull_sig(mul)
        rebuild_mull = mull_sig != getattr(self, "_mull_render_sig", None)
        self._mull_render_sig = mull_sig

        # 左窗每次都重画（局面确实变了）；右窗只在牌库真变时重建，
        # 否则出一张牌就把整棵牌库控件 destroy 一遍，右窗白白闪一下。
        # 对战信息是常驻控件，只 forget 位置，等下原地更新文字，不 destroy。
        battle_box = getattr(self, "_battle_box", None)
        for child in self.body.winfo_children():
            if battle_box is not None and child is battle_box:
                child.pack_forget()
            else:
                child.destroy()
        if panes and rebuild_deck:
            for child in panes["deck"]["body"].winfo_children():
                child.destroy()
        if panes and rebuild_mull:
            for key in panes:
                if key.startswith("mull"):
                    for child in panes[key]["body"].winfo_children():
                        child.destroy()
        # 左窗控件换了，动效目标跟着失效；右窗没重建的话，它的动效目标还有效，留着
        if hasattr(self, "_fx_targets"):
            deck_win = panes["deck"]["win"] if panes else None
            battle_mark = getattr(self, "_battle_mark", None)
            kept = []
            for target in self._fx_targets:
                try:
                    top = target[0].winfo_toplevel()
                except Exception:
                    continue
                # 右窗没重建的目标还有效；对战信息标题是常驻控件，也留着继续发光。
                if (top is deck_win and not rebuild_deck) or target[0] is battle_mark:
                    kept.append(target)
            self._fx_targets = kept

        phase = snap.get("phase")
        turn = snap.get("turn") or 0
        ours = snap.get("is_our_turn")
        opp = (snap.get("opp") or {}).get("class_cn") or "?"
        phase_text = {"mulligan": "留牌", "playing": "对局中", "game_over": "已结束"}.get(phase, "待机")
        if not snap.get("turn_known", True):
            owner = "回合判断中"
        else:
            owner = "我方" if ours else "对方"
        # 顶栏随回合变色：对局中分我方/对方，其余阶段弱化不抢眼
        header_fg = (GOLD if ours else BLUE) if phase == "playing" else MUTED
        self.header_label.config(
            text=f"T{turn} · {owner} · vs {opp}    {phase_text}" if turn else f"vs {opp}    {phase_text}",
            fg=header_fg,
        )
        self.source_label.config(text="示例" if snap.get("demo") else "", fg=YELLOW if snap.get("demo") else MUTED)
        self._sync_bar("等待对局")

        # 只在「我方回合且对局进行中」展示 AI 决策；否则上一回合的建议会一直挂着，
        # 看起来像“现在该这么打”，而实际上已经轮不到你了。
        if snap.get("phase") != "playing" or not snap.get("is_our_turn"):
            if self._ai_pick or self._ai_text or self._ai_route:
                self._ai_pick = None
                self._pick_gap = 0.0
                self._ai_text = ""
                self._ai_route = None

        mull_advice = mul.get("advice") or []

        # 结束回合阶段比回合归属切换早到：这时 advisor 可能仍认为是我方回合，
        # 建议得先撤掉，否则看起来还像「现在该这么打」。
        turn_ending = bool(snap.get("turn_ending"))
        advice = {} if turn_ending else (snap.get("advice") or {})
        if turn_ending:
            self._strip("回合已结束", fg=MUTED, bg=PANEL)

        # 先看局面再决定怎么打：对战信息放到建议卡上方，别让建议盖住血量/牌库。
        # 这块每次出牌都会变，做成常驻控件只改文字，不跟着 body 一起 destroy。
        self._render_battle_info(snap)

        # AI 路线 / 发现抉择 / 引擎建议本来是三张卡，合成一张「本回合建议」
        self._render_advice_card(advice)
        if advice.get("lethal"):
            self._render_lethal_card(advice)

        choice = snap.get("choice") or {}
        options = choice.get("options") or []
        if len(options) >= 2:
            inner_c = self._section("待你选择", "发现" if choice.get("type") == "GENERAL" else str(choice.get("type")))
            for i, opt in enumerate(options[:4], 1):
                row = tk.Frame(inner_c, bg=PANEL)
                row.pack(fill="x", pady=1)
                chosen = bool(self._ai_pick) and self._ai_pick[0] == str(opt.get("name"))
                tk.Label(row, text=str(i), width=2, bg=PANEL_HI, fg=GOLD if chosen else MUTED,
                         font=(FONT, self.font_size + 1, "bold")).pack(side="left", padx=(3, 4), pady=1)
                tk.Label(row, text=str(opt.get("name")), bg=PANEL, fg=GOLD if chosen else TEXT,
                         font=(FONT, self.font_size - 1, "bold" if chosen else "normal"),
                         anchor="w").pack(side="left")
                if chosen:
                    tk.Label(row, text="← AI", bg=PANEL, fg=GOLD,
                             font=(FONT, self.font_size - 3)).pack(side="right")
            if self._ai_pick:
                tk.Label(inner_c, text=self._ai_pick[1], bg=PANEL, fg=MUTED,
                         font=(FONT, self.font_size - 2), anchor="w", justify="left",
                         wraplength=self.width - 46).pack(fill="x", pady=(2, 0))

        # 牌库画到右窗：独立拖动。牌库没变就别动右窗控件，出牌时不闪
        if rebuild_deck or not panes:
            self._render_in_pane("deck", self._render_deck, snap.get("deck") or {})

        # 留牌建议：一张牌一扇小窗，横着并排贴在选牌卡下面，左窗不再展示。
        # 选完牌（离开留牌阶段）就自动收起，别挂在选牌位上挡着。
        # 兜底那次例外：客户端留牌阶段不给手牌 id，进对局才补出来，
        # 那时还没见过留牌阶段，得让它露出来，否则这些客户端一张建议都看不到。
        if phase == "mulligan" and mull_advice:
            self._mull_seen_in_mulligan = True
        self._mull_needed = bool(mull_advice) and (
            phase == "mulligan" or not getattr(self, "_mull_seen_in_mulligan", False))
        self._mull_boxes_used = min(len(mull_advice), MULL_COUNT) if self._mull_needed else 0
        if panes and self._mull_needed:
            count = self._mull_boxes_used
            for i in range(count):
                key = f"mull{i}"
                if key not in panes:
                    continue
                # 3 张和 4 张起手卡牌位置不同，按实际张数重摆没拖动过的窗
                if i < len(self._mull_auto) and self._mull_auto[i]:
                    pos = self._mull_default_pos(i, count)
                    if pos != list(panes[key]["pos"]):
                        panes[key]["pos"] = list(pos)
                        self._mull_pos[i] = list(pos)
                        self._last_mull_geoms.pop(key, None)
                if rebuild_mull or not panes[key]["body"].winfo_children():
                    row = mull_advice[i]
                    self._render_in_pane(key, lambda r: self._render_mull_card(r), row)
        self._sync_panes_visibility()

        # 以下都是「参考性」信息，默认折叠，靠后放，别挤掉要动手的块
        self._render_tag_weights(snap.get("tag_weights"))
        self._render_passive(snap.get("passive") or {})
        self._render_cthun(snap.get("cthun") or {})

        warning = snap.get("warning") or ""
        if warning:
            self._strip(warning, fg="#e3b341", bg="#2d2614")
        self._request_fit()

    def _render_advice_card(self, advice: dict[str, Any]) -> Any:
        """路线 / 发现抉择 / 引擎建议 / 防对面的牌合成一张卡，固定高度、滚轮翻页。

        每行先收成一个「画法」再按可见窗口重画：内容再长也不会把窗口越撑越高。
        """
        self._advice_rows = []
        lines = advice.get("lines") or []
        route = getattr(self, "_ai_route", None)
        pick = getattr(self, "_ai_pick", None)
        defense = advice.get("defense") or []
        lethal_on = bool(advice.get("lethal"))
        # 局面每次刷新都会整块重画：内容没变就留住滚动位置，别把人弹回顶部
        key = (tuple(l.get("title") for l in lines),
               tuple(s.get("text") for s in (route or [])),
               pick[0] if pick else None, tuple(defense))
        if key != getattr(self, "_advice_key", None):
            self._advice_scroll = 0
        self._advice_key = key
        if not lines and not route and not pick and not lethal_on and not defense:
            return None
        inner = self._section("本回合建议", accent=True)
        rows: list = []
        if route:
            pos_cn = {"left": "最左", "right": "最右"}
            for i, step in enumerate(route[:6], 1):
                label = step["text"]
                if step.get("pos"):
                    p = pos_cn.get(step["pos"], f"第{step['pos']}位")
                    label += f"（放{p}）"
                matched = bool(step.get("matched"))
                tip = "" if matched else (step.get("why") or "需人工")
                rows.append(lambda parent, i=i, label=label, tip=tip, matched=matched:
                            self._advice_route_row(parent, i, label, tip, matched))
        elif pick:
            rows.append(lambda parent, name=pick[0]: tk.Label(
                parent, text=name, bg=PANEL, fg=GOLD,
                font=(FONT, self.font_size + 1, "bold"), anchor="w",
                justify="left", wraplength=self.width - 46).pack(fill="x"))
            rows.append(lambda parent, reason=pick[1]: tk.Label(
                parent, text=reason, bg=PANEL, fg=MUTED,
                font=(FONT, self.font_size - 2), anchor="w", justify="left",
                wraplength=self.width - 46).pack(fill="x"))
            # 分差只在真的算过时显示：0 是初值，9.9/99 是规则化选择或只有一个候选
            gap = getattr(self, "_pick_gap", 0.0) or 0.0
            if 0.0 < gap < 9.0:
                tip = f"与第二名差 {gap:.1f} 分" + ("（咬得紧）" if gap < 1.0 else "")
                rows.append(lambda parent, tip=tip: tk.Label(
                    parent, text=tip, bg=PANEL, fg=BLUE,
                    font=(FONT, self.font_size - 3), anchor="w", justify="left",
                    wraplength=self.width - 46).pack(fill="x"))
        # AI 与引擎不一致时留一行小字对照，别让两个结论看起来是同一件事
        if pick and not lethal_on and lines and (lines[0].get("title") or "") != pick[0]:
            note = "与 AI 决策不一致，供对照" if self._pick_source == "AI" else "引擎独立评估，仅供参考"
            rows.append(lambda parent, note=note: tk.Label(
                parent, text=note, bg=PANEL, fg="#c9a05a",
                font=(FONT, self.font_size - 3), anchor="w").pack(fill="x", pady=(0, 2)))
        for i, line in enumerate(lines[:3]):
            first = i == 0
            rank = line.get("rank", i + 1)
            rows.append(lambda parent, line=line, first=first, rank=rank:
                        self._advice_line_head(parent, line, first, rank))
            if first and line.get("reason"):
                reason = line["reason"]
                rows.append(lambda parent, reason=reason: tk.Label(
                    parent, text=reason, bg=PANEL, fg="#8b949e",
                    font=(FONT, self.font_size - 2), anchor="w", justify="left",
                    wraplength=self.width - 46).pack(fill="x", padx=(24, 0), pady=(3, 0)))
        # 防对面的牌原来挂在卡片外面，一起收进可滚列表
        defense = advice.get("defense") or []
        if defense:
            rows.append(lambda parent: tk.Frame(parent, bg="#30363d", height=1).pack(fill="x", pady=(7, 4)))
            rows.append(lambda parent: tk.Label(
                parent, text="防对面的牌", bg=PANEL, fg="#8b949e",
                font=(FONT, self.font_size - 3), anchor="w").pack(fill="x"))
            for dline in defense:
                rows.append(lambda parent, dline=dline: tk.Label(
                    parent, text=dline, bg=PANEL, fg="#e3b341",
                    font=(FONT, self.font_size - 2), anchor="w", justify="left",
                    wraplength=self.width - 46).pack(fill="x", pady=1))

        self._advice_rows = rows
        row = tk.Frame(inner, bg=PANEL)
        row.pack(fill="x")
        self._advice_list = tk.Frame(row, bg=PANEL)
        self._advice_list.pack(side="left", fill="x", expand=True)
        self._advice_bar = tk.Frame(row, bg="#21262d", width=4)
        self._advice_bar.pack(side="right", fill="y")
        self._draw_advice_rows()
        return inner

    def _advice_route_row(self, parent, i: int, label: str, tip: str, matched: bool) -> None:
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=1)
        tk.Label(row, text=str(i), width=2, bg=PANEL_HI, fg=GOLD,
                 font=(FONT, self.font_size + 1, "bold")).pack(side="left", padx=(3, 4), pady=1)
        tk.Label(row, text=label, bg=PANEL,
                 fg=TEXT if matched else "#c9a05a",
                 font=(FONT, self.font_size - 1), anchor="w", justify="left",
                 wraplength=self.width - 70).pack(side="left")
        if tip:
            tk.Label(row, text=tip, bg=PANEL, fg="#c9a05a",
                     font=(FONT, self.font_size - 3)).pack(side="right")

    def _advice_line_head(self, parent, line: dict, first: bool, rank: int) -> None:
        if not first:
            # 多条建议间划一道，扫读时不会把两条结论连成一句
            tk.Frame(parent, bg="#30363d", height=1).pack(fill="x", pady=(4, 2))
        head = tk.Frame(parent, bg=PANEL)
        head.pack(fill="x", pady=(0 if first else 4, 0))
        tk.Label(head, text=str(rank), width=2, bg=PANEL_HI, fg=GOLD if first else MUTED,
                 font=(FONT, self.font_size + 1, "bold")).pack(side="left", padx=(3, 4), pady=1)
        title = line.get("title") or ""
        prob = re.search(r"（(\d{1,3})%）", title)
        if prob:
            # 概率拆成右侧小签，标题回归纯文字，扫起来不被数字截断
            title = title[:prob.start()] + title[prob.end():]
        tk.Label(head, text=title, bg=PANEL, fg=GOLD if first else MUTED,
                 font=(FONT, self.font_size - 1 + (1 if first else 0), "bold" if first else "normal"),
                 anchor="w", justify="left", wraplength=self.width - 70).pack(side="left", padx=(5, 0))
        if prob:
            tk.Label(head, text=prob.group(1) + "%", bg=PANEL, fg=BLUE,
                     font=(FONT, self.font_size - 2)).pack(side="right")
        score = line.get("score")
        if score:
            tk.Label(head, text=str(score), bg=PANEL, fg=GOLD if first else MUTED,
                     font=(FONT, self.font_size - 2)).pack(side="right")

    def _render_lethal_card(self, advice: dict[str, Any]) -> None:
        """红条和斩杀步骤原来散在两处，合成一张「能斩」卡。"""
        dmg = advice.get("lethal_damage", 0)
        inner = self._section("能斩", display_title=f"能斩 · {dmg} 点", accent=True)
        banner = tk.Label(inner, text=f"可直接斩杀（{dmg} 点伤害）", bg=PANEL, fg=RED_HI,
                          font=(FONT, self.font_size - 1, "bold"), anchor="w")
        banner.pack(fill="x")
        if hasattr(self, "_fx_targets"):
            self._fx_targets.append((banner, "lethal"))
        lines = advice.get("lines") or []
        steps = (lines[0].get("actions") if lines else None) or []
        for i, step in enumerate(steps[:8], 1):
            row = tk.Frame(inner, bg=PANEL)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=str(i), bg="#3d1418", fg="#ffb3ad",
                     font=(FONT, self.font_size - 3, "bold"), width=2).pack(side="left")
            tk.Label(row, text=str(step), bg=PANEL, fg=TEXT,
                     font=(FONT, self.font_size - 1), anchor="w", justify="left",
                     wraplength=self.width - 70).pack(side="left")

    def _render_in_pane(self, key: str, fn: Any, data: Any) -> None:
        """把某个分区画到卫星窗，画完还原 self.body 指向左窗。

        _section / _draw_deck_rows 等都从 self.body 取父控件，所以这里临时改指向；
        大量测试直接读 ov.body 和 ov._deck_list，必须还原，且这些属性名不变。
        """
        pane = getattr(self, "_panes", {}).get(key)
        if pane is None:
            fn(data)
            return
        original = self.body
        try:
            self.body = pane["body"]
            fn(data)
        finally:
            self.body = original

    def _deck_sig(self, deck: dict[str, Any]) -> tuple:
        """牌库窗真正画出来的东西：张数、组成、动态宽度、字号、折叠状态。"""
        return (
            deck.get("left"),
            deck.get("summary"),
            tuple((c.get("id"), c.get("count"), c.get("name"), c.get("cost"),
                   c.get("type_cn"))
                  for c in (deck.get("cards") or [])),
            self.deck_width,
            self.font_size,
            "牌库剩余" in self._collapsed,
        )

    def _mull_sig(self, mul: dict[str, Any]) -> tuple:
        """留牌窗真正画出来的：建议行内容 + 宽度/字号；出牌不改它就不重建。"""
        return (
            tuple((r.get("action"), r.get("name"), r.get("cost"), r.get("score"),
                   r.get("reason")) for r in (mul.get("advice") or [])),
            self.mull_width,
            self.font_size,
        )

    def _render_deck(self, deck: dict[str, Any]) -> None:
        """牌库剩余：标题只写张数，明细从高费到低费按类型着色列名字/数量，滚轮翻页。"""
        cards = deck.get("cards") or []
        left = deck.get("left")
        if not cards and left is None:
            # 连牌库张数都不知道＝认不出卡组，整块不画，别编一个空牌库出来
            return
        tail = "未知" if left is None else str(left)
        # 张数左栏对战信息已有，标题不再重复（tail 留作抽取率口径）
        inner = self._section("牌库剩余", display_title="牌库剩余")
        if deck.get("summary"):
            # 一句话打法放在标题下、明细上，弱化显示免得抢建议卡的注意力
            # (0, 2) 这种上下不等的留白只能给 pack，Label 自己的 pady 只认单值
            tk.Label(inner, text=f"打法：{deck['summary']}", bg=PANEL, fg=MUTED,
                     font=(FONT, self.font_size - 1), anchor="w", justify="left",
                     wraplength=self.deck_width - 20).pack(fill="x", pady=(0, 2))
        if not cards:
            # 牌库抽干也要留一行字，别让右窗塌成一整片底色
            if isinstance(left, int) and left > 0:
                text = f"还有 {left} 张未识别（明细不完整）"
                font_size = self.font_size - 2
            else:
                text = "牌库已空"
                font_size = self.font_size - 1
            tk.Label(inner, text=text, bg=PANEL, fg=MUTED,
                     font=(FONT, font_size), anchor="w").pack(fill="x", pady=1)
            return
        # 牌没变就留住滚动位置：日志静止时 _update 每秒都会重画一帧，
        # 每次清零的话刚滚下去就被弹回顶部
        key = tuple((c.get("id"), c.get("count")) for c in cards)
        if key != getattr(self, "_deck_key", None):
            self._deck_scroll = 0
        self._deck_key = key
        self._deck_cards = cards
        self._deck_left = left
        row = tk.Frame(inner, bg=PANEL)
        row.pack(fill="x")
        self._deck_list = tk.Frame(row, bg=PANEL)
        self._deck_list.pack(side="left", fill="x", expand=True)
        self._deck_bar = tk.Frame(row, bg="#21262d", width=4)
        self._deck_bar.pack(side="right", fill="y")
        self._draw_deck_rows()
        # 自动认出的套牌常是残套（Decks.log 只记到部分牌），明细凑不满标题的
        # 真实张数；差多少就明说，不编牌名，也不拿残明细冒充完整牌库
        known = sum(c.get("count", 1) for c in cards)
        unknown = left - known if isinstance(left, int) and left > known else 0
        if unknown:
            tk.Label(inner, text=f"还有 {unknown} 张未识别（明细不完整）",
                     bg=PANEL, fg=MUTED, font=(FONT, self.font_size - 2),
                     anchor="w", justify="left").pack(fill="x", pady=(2, 0))

    def _draw_deck_rows(self) -> None:
        box = getattr(self, "_deck_list", None)
        bar = getattr(self, "_deck_bar", None)
        if box is None or bar is None:
            return
        cards = self._deck_cards
        start = self._deck_scroll
        for c in list(box.winfo_children()):
            c.destroy()
        total_left = getattr(self, "_deck_left", None)
        for c in cards[start:start + DECK_VISIBLE_ROWS]:
            count = c.get("count", 1)
            # 抽取率 = 这张牌还剩几张 ÷ 牌库还剩几张（下一抽命中率）
            rate = (f"{min(1.0, count / total_left):.0%}"
                    if isinstance(total_left, int) and total_left > 0 else "未知")
            line = tk.Frame(box, bg=PANEL)
            line.pack(fill="x", pady=1)
            # 左侧稀有度竖条：仿卡牌库的宝石边，扫一眼知道这张牌值不值钱
            rarity = RARITY_COLOR.get(c.get("rarity") or "", RARITY_EDGE)
            tk.Frame(line, bg=rarity, width=3).pack(side="left", fill="y")
            # 行内只留费用 / 名称：费用贴行首，名称占中间；抽取率移到悬停详情。
            # 费用做成小宝石托：亮一档的底 + 金数字，扫一列就能读出曲线
            tk.Label(line, text=str(c.get("cost", "?")), width=2, bg=PANEL_HI, fg=GOLD,
                     font=(FONT, self.font_size + 1, "bold")).pack(side="left", padx=(3, 4), pady=1)
            # 名称按类型着色，扫一眼分出随从/法术/武器；未知类型退回普通字色
            tone = TYPE_COLOR.get(c.get("type_cn") or "", TEXT_SOFT)
            # 折行宽度要扣掉行内已经占掉的：稀有度条 3 + 费用托（含 padx）最大 36+7
            # + 窗内外边距 44；按最大字号算，否则长牌名折出来的行仍比可用宽度宽，
            # 右边会被行边界裁掉（"×2" 直接看不见）
            # ×1 不写：单张牌不占宽度，一眼扫过去只看到有重复的
            name = c.get('name', '?')
            name_lbl = tk.Label(line, text=name if count == 1 else f"{name} ×{count}",
                                bg=PANEL, fg=tone, font=(FONT, self.font_size + 1),
                                anchor="w", justify="left", wraplength=self.deck_width - 90)
            name_lbl.pack(side="left", fill="x", expand=True)
            # 悬停详情：Enter 延时弹、Leave 收起。整棵子树都要绑（Enter 不冒泡），
            # 延时长一点免得鼠标划过就闪一下。
            payload = dict(c)
            payload["count"] = count
            payload["rate"] = rate
            self._bind_deck_tip(line, payload)
        for c in list(bar.winfo_children()):
            c.destroy()
        track_h = DECK_VISIBLE_ROWS * 18
        cv = tk.Canvas(bar, width=4, height=track_h, bg="#21262d",
                       highlightthickness=0, bd=0)
        cv.pack(fill="y")
        total = len(cards)
        if total > DECK_VISIBLE_ROWS:
            h = max(8, int(track_h * DECK_VISIBLE_ROWS / total))
            max_start = total - DECK_VISIBLE_ROWS
            top = int((track_h - h) * start / max_start) if max_start else 0
            cv.create_rectangle(0, top, 4, top + h, fill=GOLD, width=0)
        self._bind_wheel_tree(box, self._on_deck_wheel)
        self._bind_wheel_tree(bar, self._on_deck_wheel)

    def _bind_deck_tip(self, line, payload: dict) -> None:
        """给整行（含子控件）挂悬停：Enter 延时弹、Leave 收起。"""
        self._hide_deck_tip()
        for w in [line, *self._iter_descendants(line)]:
            w.bind("<Enter>", lambda e, p=payload: self._defer_deck_tip(p, e))
            w.bind("<Leave>", lambda e: self._hide_deck_tip())

    def _iter_descendants(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self._iter_descendants(child)

    def _defer_deck_tip(self, payload: dict, event) -> None:
        self._hide_deck_tip()
        root = getattr(self, "root", None)
        if root is None:
            return
        x = getattr(event, "x_root", 0) or 0
        y = getattr(event, "y_root", 0) or 0
        ident = root.after(300, lambda: self._show_deck_tip(payload, x, y))
        self._deck_tip_after = ident

    def _hide_deck_tip(self) -> None:
        root = getattr(self, "root", None)
        ident = getattr(self, "_deck_tip_after", None)
        if root is not None and ident:
            try:
                root.after_cancel(ident)
            except Exception:
                pass
        self._deck_tip_after = None
        tip = getattr(self, "_deck_tip_win", None)
        if tip is not None:
            try:
                tip.destroy()
            except Exception:
                pass
        self._deck_tip_win = None

    def _show_deck_tip(self, payload: dict, x: int, y: int) -> None:
        """鼠标旁弹出无边框置顶详情窗，内容按卡牌 id 现查卡库。"""
        self._hide_deck_tip()
        root = getattr(self, "root", None)
        if root is None:
            return
        card = None
        db = getattr(self, "cards", None)
        cid = payload.get("id")
        if db is not None and cid:
            try:
                card = db.get(cid)
            except Exception:
                card = None
        if card is None:
            # 卡库查不到（老快照/未缓存）：只用行里已有的字段拼一张最小卡
            reverse_type = {v: k for k, v in TYPE_CN.items()}
            card = Card(id=str(cid or ""), name=str(payload.get("name") or "?"),
                        cost=int(payload.get("cost") or 0),
                        type=reverse_type.get(payload.get("type_cn") or "", "MINION"))
        lines = _deck_tip_lines(card, int(payload.get("count") or 1),
                                str(payload.get("rate") or "未知"),
                                tuple(payload.get("func_tags") or ()))
        tip = tk.Toplevel(root)
        tip.overrideredirect(True)
        try:
            tip.attributes("-topmost", True)
            tip.attributes("-alpha", 0.94)
        except Exception:
            pass
        tip.configure(bg=PANEL)
        # 描边取稀有度宝石色：标题栏下方那条线就是这张牌的「稀有度」
        rarity = RARITY_COLOR.get(
            str(payload.get("rarity") or RARITY_CN.get(card.rarity, "")), RARITY_EDGE)
        tip.configure(highlightthickness=1, highlightbackground=rarity,
                      highlightcolor=rarity)
        title_bar = tk.Frame(tip, bg=PANEL_HI)
        title_bar.pack(fill="x")
        big = self.font_size + 1
        tk.Label(title_bar, text=lines[0], bg=PANEL_HI, fg=TEXT,
                 font=(FONT, big, "bold"), anchor="w", justify="left",
                 wraplength=_TIP_WIDTH - 16).pack(fill="x", padx=10, pady=(6, 5))
        tk.Frame(tip, bg=rarity, height=2).pack(fill="x")
        # 详情整体大一号：卡面长文折行，别挤成一行小字
        for line in lines[1:]:
            tk.Label(tip, text=line, bg=PANEL, fg=TEXT_SOFT,
                     font=(FONT, big), anchor="w", justify="left",
                     wraplength=_TIP_WIDTH - 16).pack(fill="x", padx=10, pady=1)
        # 固定尺寸、水平居中；大小已知，不必等控件量尺寸
        sw = getattr(root, "winfo_screenwidth", lambda: 1920)()
        sh = getattr(root, "winfo_screenheight", lambda: 1080)()
        tx = max(0, (sw - _TIP_WIDTH) // 2)
        ty = min(y + 16, max(0, sh - _TIP_HEIGHT - 4))
        tip.geometry(f"{_TIP_WIDTH}x{_TIP_HEIGHT}+{tx}+{ty}")
        self._deck_tip_win = tip
        self._deck_tip_geom = (_TIP_WIDTH, _TIP_HEIGHT, tx, ty)

    def _on_deck_wheel(self, event) -> None:
        cards = getattr(self, "_deck_cards", None) or []
        total = len(cards)
        if total <= DECK_VISIBLE_ROWS:
            return
        self._deck_scroll = max(0, min(total - DECK_VISIBLE_ROWS,
                                       self._deck_scroll + _wheel_dir(event)))
        self._draw_deck_rows()

    def _draw_advice_rows(self) -> None:
        box = getattr(self, "_advice_list", None)
        bar = getattr(self, "_advice_bar", None)
        if box is None or bar is None:
            return
        rows = self._advice_rows
        start = self._advice_scroll
        for c in list(box.winfo_children()):
            c.destroy()
        for fn in rows[start:start + ADVICE_VISIBLE_ROWS]:
            fn(box)
        for c in list(bar.winfo_children()):
            c.destroy()
        total = len(rows)
        if total > ADVICE_VISIBLE_ROWS:
            track_h = ADVICE_VISIBLE_ROWS * 18
            cv = tk.Canvas(bar, width=4, height=track_h, bg="#21262d",
                           highlightthickness=0, bd=0)
            cv.pack(fill="y")
            h = max(8, int(track_h * ADVICE_VISIBLE_ROWS / total))
            max_start = total - ADVICE_VISIBLE_ROWS
            top = int((track_h - h) * start / max_start) if max_start else 0
            cv.create_rectangle(0, top, 4, top + h, fill=GOLD, width=0)
        self._bind_wheel_tree(box, self._on_advice_wheel)
        self._bind_wheel_tree(bar, self._on_advice_wheel)

    def _on_advice_wheel(self, event) -> None:
        rows = getattr(self, "_advice_rows", None) or []
        total = len(rows)
        if total <= ADVICE_VISIBLE_ROWS:
            return
        self._advice_scroll = max(0, min(total - ADVICE_VISIBLE_ROWS,
                                         self._advice_scroll + _wheel_dir(event)))
        self._draw_advice_rows()

    def _render_prediction(self, pred: dict[str, Any], parent: Any | None = None) -> None:
        """对手预判精简成一行，并进对战信息；不再单开一扇窗。"""
        if not pred:
            return
        text, tone = self._prediction_text(pred)
        tk.Label(parent or self.body, text=text, bg=PANEL, fg=tone,
                 font=(FONT, self.font_size - 1), anchor="w", justify="left",
                 wraplength=self.width - 46).pack(fill="x", pady=(2, 0))

    def _render_tag_weights(self, tag_weights: Any) -> None:
        """折叠时标题给出权重摘要；展开才画标签与理由；缺字段就什么都不画。"""
        tops, reasons = _weight_summary(tag_weights)
        if not tops:
            return
        if "本回合偏重" in self._collapsed:
            # 折叠时标题行直接给摘要，卡片不空着；太长会挤掉标题就截断
            kicker = " · ".join(tops)
            if len(kicker) > 16:
                kicker = kicker[:16] + "…"
            self._section("本回合偏重", kicker)
            return
        inner = self._section("本回合偏重", "标签权重")
        tk.Label(inner, text=" · ".join(tops), bg=PANEL, fg=GOLD,
                 font=(FONT, self.font_size - 2, "bold"), anchor="w", justify="left",
                 wraplength=self.width - 46).pack(fill="x")
        for line in reasons:
            tk.Label(inner, text=line, bg=PANEL, fg=MUTED,
                     font=(FONT, self.font_size - 3), anchor="w", justify="left",
                     wraplength=self.width - 46).pack(fill="x", pady=(2, 0))

    def _render_passive(self, passive: dict[str, Any]) -> None:
        every = int(passive.get("every") or 0)
        played = int(passive.get("played") or 0)
        if every <= 0:
            return
        left = every - (played % every)
        tip = "下一只就触发" if left == 1 else f"还差 {left} 只触发"
        inner = self._section("被动计数")
        tk.Label(inner, text=f"{passive.get('name') or '被动'} · 已 {played} 只 · {tip}",
                 bg=PANEL, fg=MUTED, font=(FONT, self.font_size - 3), anchor="w").pack(fill="x")

    def _render_cthun(self, cthun: dict[str, Any]) -> None:
        if not cthun.get("count"):
            return
        mark = "（强化已解锁 ×4）" if cthun.get("tripled") else ""
        inner = self._section("克苏恩")
        tk.Label(inner, text=f"克苏恩技能 {cthun.get('count')}/{cthun.get('total')}{mark}",
                 bg=PANEL, fg=GOLD if cthun.get("tripled") else MUTED,
                 font=(FONT, self.font_size - 3), anchor="w").pack(fill="x")

    def _render_mull_card(self, r: dict[str, Any]) -> None:
        """一条结论：只有「留/换」一个字，居中。

        牌就在窗正上方，牌名/费用/理由都是多余的；一条窗只回答「这张换不换」。
        """
        keep = r.get("action") == "keep"
        row = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        row.pack(fill="both", expand=True)
        tk.Label(row, text="留" if keep else "换", bg=PANEL,
                 fg=GREEN if keep else RED,
                 font=(FONT, self.font_size + 1, "bold")).pack(
            fill="both", expand=True)
