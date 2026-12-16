"""悬浮窗：一个无边框、始终置顶的原生窗口。

为什么是 Tkinter：Python 自带，双击就能跑，不需要 WebView2 运行时、不需要 pip、
不需要 Node。代价是样式能力有限，所以这里全部用 Frame/Label/Canvas 手搭，
配色参考炉石的金+深蓝，字号克制，只放「一眼能看完」的信息。

窗口行为（都是和用户确认过的）：
  · 无边框、始终置顶、按住顶部拖动、位置/透明度/字号记住
  · 右键菜单：透明度、字号、收起、退出
  · F8 全局显隐（用 GetAsyncKeyState 轮询，避免另开消息循环）
  · 不在对局时自动缩成一条 28px 细条
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from typing import Any

from .advisor import Advisor
from . import ai as ai_mod
from . import decks as decks_mod
from . import logutil
from . import cards as cards_mod
from .cards import CardDB
from .live import SourceManager
from .paths import (
    ADVICE_LOG_JSONL, DATA_DIR, EFFECTS_PENDING_JSONL,
    LAST_REVIEW_JSON, WINDOW_JSON,
)
from .state import GameState
from .ui_ai import AiWorkers
from .ui_render import Renderer
from .ui_review import ReviewPanel
from .ui_widgets import Widgets

from .ui_text import _fmt_weight, _weight_summary, hud_row  # noqa: F401
from .ui_theme import (  # noqa: F401
    ADVICE_VISIBLE_ROWS, BG, BLUE, BORDER, COLLAPSED_H, DEFAULT_COLLAPSED,
    DEFAULT_FONT_SIZE, DEFAULT_WIDTH, DECK_VISIBLE_ROWS, DECK_WIDTH, FONT, FONT_MAX,
    FONT_MIN, GOLD, GOLD_HI, GREEN, LAYOUT_VERSION, MULL_BOX_H, MULL_BOX_W,
    MULL_CENTER_X, MULL_CENTER_Y, MULL_COUNT, MULL_LAYOUT_VERSION, MUTED,
    PANEL, PANEL_HI, RARITY_COLOR,
    RARITY_EDGE, RED, RED_HI, TEXT, TEXT_SOFT, TYPE_COLOR, WEIGHT_REASON_WORDS,
    WEIGHT_TOP_N, YELLOW, mix_color, pulse,
)
from .ui_state import _as_float, _as_int, _as_set, _load_state, _save_state  # noqa: F401

STATE_PATH = WINDOW_JSON

# 局末复盘只展示这么久，过了就收成细条：一直挂着上一局会挡视线
REVIEW_DISPLAY_SECS = 30.0


class Overlay(AiWorkers, ReviewPanel, Widgets, Renderer):
    def __init__(self, cards: CardDB, *, demo: bool = False, log_path: Path | None = None) -> None:
        self.cards = cards
        self.advisor = Advisor(cards)
        self.manager = SourceManager(cards, demo=demo, log_path=log_path)

        saved = _load_state()
        same_layout = _as_int(saved.get("layout", 0), 0) == LAYOUT_VERSION
        self.alpha = _as_float(saved.get("alpha", 0.90), 0.90, 0.35, 1.0) if same_layout else 0.90
        # 背景模式：solid（整窗半透明，看得清） / key（把底色抠成真透明，缝隙能看见游戏）
        self.bg_mode = saved.get("bg_mode", "solid") if same_layout else "solid"
        # 布局版本变了就别认旧字号：老 window.json 里存的字号不该盖住新默认
        self.font_size = (_as_int(saved.get("font_size", DEFAULT_FONT_SIZE),
                                  DEFAULT_FONT_SIZE, FONT_MIN, FONT_MAX)
                          if same_layout else DEFAULT_FONT_SIZE)
        self.pos = (_as_int(saved.get("x", 40), 40), _as_int(saved.get("y", 60), 60))
        self.width = _as_int(saved.get("w", DEFAULT_WIDTH), DEFAULT_WIDTH, 120) if same_layout else DEFAULT_WIDTH
        # 右窗固定比左窗窄，不进 window.json：行内只放费用/名称/抽取率，够用
        self.deck_width = DECK_WIDTH
        # 两窗各自记住摆位：布局版本变了就回到默认，位置各自独立，互不牵连
        # 左窗(其他信息)=root x40，右窗(牌库剩余)=Toplevel；对手预判已并进左窗的对战信息
        self._deck_pos = (_as_int(saved.get("right_x", 580), 580),
                          _as_int(saved.get("right_y", 60), 60)) if same_layout else (580, 60)
        # 起手留牌：一张牌一扇小窗，宽度固定，也不进 window.json
        self.mull_width = MULL_BOX_W
        # 起手阶段才显示留牌小窗
        self._mull_needed = False
        self._mull_boxes_used = 0
        # 本局是否真的见过留牌阶段：见过之后离场就收，别再兜底常驻
        self._mull_seen_in_mulligan = False
        self._last_mull_geoms: dict[str, tuple] = {}
        # 四扇窗各自记位置：留牌小窗自己的版本变了就回默认（只让留牌窗让位，
        # 不牵动左窗/牌库窗），建窗时再按屏幕算。
        # 拖动过的那扇 auto=False，之后屏幕分辨率变了也不动它自己的位置。
        mull_same_layout = _as_int(saved.get("mull_layout", 0), 0) == MULL_LAYOUT_VERSION
        self._mull_pos: list[list[int]] = []
        self._mull_auto: list[bool] = []
        for i in range(MULL_COUNT):
            if mull_same_layout:
                x = _as_int(saved.get(f"mull{i}_x", -1), -1)
                y = _as_int(saved.get(f"mull{i}_y", -1), -1)
            else:
                x, y = -1, -1
            self._mull_pos.append([x, y])
            self._mull_auto.append(x < 0 or y < 0)
        self._close_widgets: set = set()   # _make_close 造的按钮，拖动时要放行
        self._panes: dict[str, dict] = {}
        self._last_sig: tuple | None = None
        self._game_over_since: float | None = None
        self._f8_down = False
        self._dragging = False
        self._fit_pending = False
        self._in_fit = False

        self.root = tk.Tk()
        self.root.withdraw()  # 先藏起来，摆好位置再显示，避免闪一下
        self.root.title("炉石 AI 助手")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", self.alpha)
        self.root.configure(bg=BG)
        # 把这个颜色抠成透明：游戏画面能从缝隙里透出来。
        # 个别环境不支持就退回「只有整体半透明」，不报错。
        self._apply_bg_mode()

        self._build_shell()
        self._build_panes()
        self.collapsed = True         # 启动先收成细条，检测到对局再展开
        self._ai_text = ""
        self._ai_pick: tuple[str, str] | None = None
        self._ai_route: list[dict] | None = None
        self._pick_source = "AI"
        self._pick_gap = 0.0                 # 0 表示这轮还没算过与第二名的分差
        # 工作线程只写这个字段，主线程在 _tick 里取走 —— Tk 不是线程安全的，
        # 从子线程直接调 root.after 有可能静默失败，导致建议永远不出现
        self._ai_result: tuple | None = None
        self._last_snap: dict[str, Any] | None = None   # 最近一帧快照，记案例时要取回合/法力
        self._case_buf: list[dict] = []          # 本局的决策案例，结束时一次性入库
        self._cases_flushed = False
        # 折叠状态的区块标题（存在 window.json 的 collapsed_sections 里）。
        # 不能和窗口自身的 collapsed 共用一个键：那个是布尔，这里读成列表，
        # 上次退出时窗口是收起的就会 set(True) 崩在启动阶段。
        # 没存过折叠意愿就用新默认；存过（哪怕空表）就完全尊重用户手动展开/收起的结果
        if "collapsed_sections" in saved:
            self._collapsed: set[str] = _as_set(saved["collapsed_sections"])
        else:
            self._collapsed: set[str] = set(DEFAULT_COLLAPSED)
        self._deck_cards: list[dict] = []
        self._deck_scroll = 0
        self._advice_rows: list = []
        self._advice_scroll = 0
        self._ai_conv = ai_mod.Conversation(ai_mod.ROUTE_SYSTEM, keep=ai_mod.KEEP_TURNS)
        # 启动不读旧复盘：等待对局时别一直挂着上一局；局末再重读并限时展示
        self._last_review: dict | None = None
        self._last_review_shown = False
        self._pending_notice = ""
        self._review_deadline: float | None = None
        self._last_state: GameState | None = None
        self._last_game_ts = ""
        self._effect_done: set[str] = set()      # 已处理过的牌名
        self._ai_turn: tuple[int, bool] | None = None
        self._fail_streak = 0         # 连续渲染失败次数
        self._render_broken = False   # 是否已切到错误提示
        self._soft_failures: int = 0          # 被兜住的异常次数（不致命但说明有东西坏了）
        self._soft_failure_kinds: dict[str, int] = {}
        self._render_collapsed()      # 必须有这一步：panel 才会真正 pack 上去
        self._show_placeholder()
        self._apply_geometry()
        self.root.deiconify()
        self.root.after(50, self._tick)
        # 每帧重画都会重建控件，动效目标只登记「这一帧」的控件，重画时清空
        self._fx_targets: list[tuple[Any, str]] = []
        self._pulse_start = time.monotonic()
        self._start_fx()

    def _build_shell(self) -> None:
        self.container = tk.Frame(self.root, bg=BG)
        self.container.pack(fill="both", expand=True)

        # 细条（不在对局时）—— 细条上也要有关闭，否则缩起来就关不掉了
        # 底色/字色跟卫星窗标题带一致：收起和展开时头是同一种样子
        self.bar = tk.Frame(self.container, bg=PANEL_HI, height=COLLAPSED_H)
        # 顺序很重要：先 pack 右侧控件（关闭、提示），最后 pack 会扩展的文字，
        # 否则 expand=True 的文字会把右侧控件挤成 0 宽 —— 关闭按钮就“消失”了
        self.bar_close, self.bar_close_label = self._make_close(self.bar, side="left")
        self.bar_hint = tk.Label(self.bar, text="F8", bg=PANEL_HI, fg="#5b636e", font=(FONT, 8), padx=8)
        self.bar_hint.pack(side="right")
        self.bar_label = tk.Label(self.bar, text="等待对局", bg=PANEL_HI, fg=GOLD,
                                  font=(FONT, 10, "bold"), anchor="w", padx=8)
        self.bar_label.pack(side="left", fill="both", expand=True)

        self.panel = tk.Frame(self.container, bg=BG)

        self.header = tk.Frame(self.panel, bg=PANEL_HI, height=30)
        self.header.pack(fill="x")
        # pack 顺序 = 占位顺序：先放左上的关闭按钮，再放贴右的来源，最后才是
        # 会 expand 的标题（它必须最后 pack，否则会把别的控件挤没）
        self.close_btn, self.close_btn_label = self._make_close(self.header, side="left")
        self.source_label = tk.Label(self.header, text="", bg=PANEL_HI, fg="#5b636e", font=(FONT, 8), padx=6)
        self.source_label.pack(side="right")
        self.header_label = tk.Label(self.header, text="", bg=PANEL_HI, fg=GOLD, font=(FONT, 10, "bold"),
                                     anchor="w", padx=8)
        self.header_label.pack(side="left", fill="both", expand=True)
        # 标题栏下面压一条金线：和卡片标题带同一个层次，窗口不再是一整块色
        tk.Frame(self.panel, bg=GOLD, height=1).pack(fill="x")

        # 内边距跟牌库窗对齐：两扇窗的卡片离窗边距离一样，看起来才是一套
        self.body = tk.Frame(self.panel, bg=BG, padx=6, pady=6)
        self.body.pack(fill="both", expand=True)

        self.root.bind("<Button-3>", self._popup_menu)
        self.container.bind("<Button-3>", self._popup_menu)
        self._build_menu()
        self._bind_drag_everywhere()

    def _build_panes(self) -> None:
        """卫星窗：右窗（牌库剩余）+ 四扇留牌小窗；左窗就是 root 本身。

        属性名 self.body/panel/pos 保持指向左窗 —— 大量测试直接读这些字段，
        不能让它们改指卫星窗。卫星窗统一用 _panes 查。
        标题故意不叫「炉石 AI 助手」：单实例互斥靠 FindWindowW 按标题抓主窗，
        撞名会把卫星窗当成主窗提到最前。
        """
        self._make_pane("deck", "牌库剩余", self._deck_pos, closable=True)
        # 起手每张牌正下方挂一条结论，各自对正上方那张牌。
        for i in range(MULL_COUNT):
            if self._mull_auto[i]:
                self._mull_pos[i] = self._mull_default_pos(i, MULL_COUNT)
            x, y = self._mull_pos[i]
            self._make_pane(f"mull{i}", "留牌建议", (x, y), closable=False, bare=True)
        # 主窗在 _build_panes 前已应用过 bg_mode，新窗要补一次才不会挡住游戏
        self._apply_bg_mode()

    def _mull_default_pos(self, i: int, count: int) -> list[int]:
        """第 i 张起手牌的结论条该摆哪：按这局实际张数取牌心比例。

        3 张起手卡牌重新居中、间距更大，4 张是另一组位置；张数对不上时退回 4 张组。
        """
        centers = MULL_CENTER_X.get(count) or MULL_CENTER_X[MULL_COUNT]
        center_x = int(self.root.winfo_screenwidth() * centers[min(i, len(centers) - 1)])
        y = int(self.root.winfo_screenheight() * MULL_CENTER_Y)
        return [center_x - MULL_BOX_W // 2, y]

    def _make_pane(self, key: str, title: str, pos, *,
                   closable: bool, bare: bool = False) -> None:
        """建一扇卫星窗。bare=True 不要标题带 —— 起手结论条只是一行字，
        再压一条「留牌建议」在牌下面就成了四块多余的膏药。"""
        win = tk.Toplevel(self.root)
        win.withdraw()                 # 待机时收起，检测到对局再显示
        win.title(f"炉石 AI · {title}")
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", self.alpha)
        win.configure(bg=BG)
        top = label = None
        if not bare:
            top = tk.Frame(win, bg=PANEL_HI, height=30)
            top.pack(fill="x")
            if closable:
                self._make_close(top, side="left")
            label = tk.Label(top, text=title, bg=PANEL_HI, fg=GOLD,
                             font=(FONT, 10, "bold"), anchor="w", padx=8)
            label.pack(side="left", fill="both", expand=True)
            # 和主窗同款：标题带下压金线，右窗才有「卡牌库」那种分层的分量
            tk.Frame(win, bg=GOLD, height=1).pack(fill="x")
        pad = 3 if bare else 6
        body = tk.Frame(win, bg=BG, padx=pad, pady=pad)
        body.pack(fill="both", expand=True)
        win.bind("<Button-3>", self._popup_menu)
        self._panes[key] = {"win": win, "top": top, "body": body,
                            "label": label, "pos": list(pos), "closable": closable}

    def _make_close(self, parent: tk.Widget, side: str = "right") -> tuple[tk.Frame, tk.Label]:
        """做一个「一看就是关闭按钮」的方块：深红底 + 白叉，悬停变亮。

        之前用的是裸的 × 字符，跟深色背景几乎融在一起 —— 用户找不到。
        """
        frame = tk.Frame(parent, bg="#5a1f24", cursor="hand2")
        pad = (6, 0) if side == "left" else (0, 6)
        frame.pack(side=side, padx=pad, pady=5)
        label = tk.Label(frame, text="\u00d7", bg="#5a1f24", fg="#ffd7d3",
                         font=(FONT, 10, "bold"), width=2, height=1, cursor="hand2")
        label.pack(padx=1, pady=0)

        def on_enter(_e=None):
            frame.configure(bg="#8b2b31")
            label.configure(bg="#8b2b31", fg="#ffffff")

        def on_leave(_e=None):
            frame.configure(bg="#5a1f24")
            label.configure(bg="#5a1f24", fg="#ffd7d3")

        for w in (frame, label):
            w.bind("<Button-1>", lambda _e: self.quit())
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)
            self._close_widgets.add(w)
        return frame, label

    def _apply_bg_mode(self) -> None:
        """切换背景：solid = 整窗半透明；key = 把 BG 抠成透明（缝隙能看见游戏）。"""
        try:
            color = BG if self.bg_mode == "key" else ""
            # 三扇窗都要抠：只抠主窗的话卫星窗仍是不透明色块，挡住游戏
            wins = [self.root] + [p["win"] for p in getattr(self, "_panes", {}).values()]
            for win in wins:
                win.attributes("-transparentcolor", color)
        except tk.TclError:
            self.bg_mode = "solid"

    def _toggle_bg_mode(self) -> None:
        self.bg_mode = "key" if self.bg_mode == "solid" else "solid"
        self._apply_bg_mode()
        self._persist()

    def _build_menu(self) -> None:
        self.menu = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=TEXT,
                            activebackground=BLUE, activeforeground="#ffffff",
                            font=(FONT, 9), bd=0)
        self.menu.add_command(label="透明度 +", command=lambda: self._bump_alpha(+0.05))
        self.menu.add_command(label="透明度 −", command=lambda: self._bump_alpha(-0.05))
        self.menu.add_separator()
        self.menu.add_command(label="字号 +", command=lambda: self._bump_font(+1))
        self.menu.add_command(label="字号 −", command=lambda: self._bump_font(-1))
        self.menu.add_separator()
        self.menu.add_command(label="收起 / 展开", command=self._toggle_collapse)
        self.menu.add_checkbutton(label="缝隙透出游戏", command=self._toggle_bg_mode,
                                  variable=tk.BooleanVar(value=self.bg_mode == "key"))
        self.menu.add_command(label="退出", command=self.quit)

    # 只绑顶栏是不够的：用户会直接按住面板正文拖，那样没反应。
    # 所以用 bind_all 接管整个窗口的左键拖动，命中「关闭按钮」时放行。
    def _bind_drag_everywhere(self) -> None:
        self.root.bind_all("<ButtonPress-1>", self._drag_start, add="+")
        self.root.bind_all("<B1-Motion>", self._drag_move, add="+")
        self.root.bind_all("<ButtonRelease-1>", self._drag_end, add="+")

    def _pane_win(self, key: str) -> tk.Widget:
        """左窗就是 root，右窗是 Toplevel。"""
        return self.root if key == "left" else self._panes[key]["win"]

    def _drag_key(self, widget: tk.Widget | None) -> str:
        """按事件落在哪个顶层窗口，判定要拖左/右哪一扇。"""
        if widget is None:
            return "left"
        try:
            top = widget.winfo_toplevel()
            if str(top) == str(self.root):
                return "left"
            for key, pane in self._panes.items():
                if str(top) == str(pane["win"]):
                    return key
        except Exception:
            pass
        return "left"

    def _is_interactive(self, widget: tk.Widget | None) -> bool:
        """这些控件要保留自己的点击行为，不能被拖动吃掉。"""
        if widget in (self.close_btn, self.close_btn_label,
                      self.bar_close, self.bar_close_label, self.menu):
            return True
        return widget in self._close_widgets

    def _drag_start(self, event: tk.Event) -> None:
        if self._is_interactive(getattr(event, "widget", None)):
            return
        key = self._drag_key(getattr(event, "widget", None))
        win = self._pane_win(key)
        self._dragging = True
        self._drag_key_active = key
        try:
            self._drag_dx = event.x_root - win.winfo_x()
            self._drag_dy = event.y_root - win.winfo_y()
        except tk.TclError:
            self._dragging = False
            self._drag_dx = self._drag_dy = 0

    def _drag_move(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        key = getattr(self, "_drag_key_active", "left")
        win = self._pane_win(key)
        try:
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            pane_width = {"left": self.width, "deck": self.deck_width,
                          }.get(key, self.mull_width if key.startswith("mull") else self.width)
            x = max(-pane_width + 60, min(event.x_root - self._drag_dx, sw - 60))
            y = max(-10, min(event.y_root - self._drag_dy, sh - COLLAPSED_H))
            if key == "left":
                self.pos = (x, y)      # 拖动过程中同步位置，避免下一次刷新把窗口弹回去
                self._apply_geometry()
            else:
                self._panes[key]["pos"] = [x, y]
                self._fit_pane(key)
        except tk.TclError:
            self._dragging = False

    def _drag_end(self, _event: tk.Event) -> None:
        if self._dragging:
            self._dragging = False
            key = getattr(self, "_drag_key_active", "left")
            win = self._pane_win(key)
            try:
                x, y = win.winfo_x(), win.winfo_y()
            except tk.TclError:
                x, y = self.pos
            if key == "left":
                self.pos = (x, y)
            elif key.startswith("mull"):
                idx = self._mull_index(key)
                if 0 <= idx < len(self._mull_pos):
                    self._mull_pos[idx] = [x, y]
                    self._mull_auto[idx] = False   # 手动摆过就不再被自动对齐覆盖
            else:
                self._panes[key]["pos"] = [x, y]
            self._persist()

    @staticmethod
    def _mull_index(key: str) -> int:
        try:
            return int(key[len("mull"):])
        except ValueError:
            return -1

    def _fit_pane(self, key: str) -> None:
        """按内容高度重排卫星窗，逻辑和左窗 _apply_geometry 一致。"""
        if key == "left":
            self._apply_geometry()
            return
        pane = self._panes[key]
        win = pane["win"]
        is_mull = key.startswith("mull")
        width = self.deck_width if key == "deck" else self.mull_width
        try:
            if is_mull:
                # 结论条只有一行，按内容自适应高度会拉到 50+px 压住卡面；
                # 锁成一条的高度，理由太长就横向滚动不换行。
                h = MULL_BOX_H
            else:
                win.update_idletasks()
                h = max(96, win.winfo_reqheight() + 2)
            x, y = pane["pos"]
            screen_w = win.winfo_screenwidth()
            x = max(-width + 60, min(x, screen_w - 60))
            screen_h = win.winfo_screenheight()
            if y + h > screen_h - 6:
                y = max(0, screen_h - 6 - h)
            # 与左窗同款节流：尺寸没变、或只是几像素高度抖动就不重排
            geom = (width, h, x, y)
            last = self._last_mull_geoms.get(key) if key != "deck" else getattr(self, "_last_pane_geom", None)
            if geom != last and not self._stable_geom(geom, last):
                win.geometry(f"{width}x{h}+{x}+{y}")
                if key == "deck":
                    self._last_pane_geom = geom
                else:
                    self._last_mull_geoms[key] = geom
        except tk.TclError:
            pass

    def _sync_panes_visibility(self) -> None:
        """待机收起时卫星窗一起隐去，只留左窗细条；对局中一起展开。

        留牌小窗例外：有留牌建议才露出，而且只露前 N 扇（N = 这局起手几张），
        建议被清掉就全部自动隐藏，别整局挂在选牌位挡着。
        """
        show = not self.collapsed
        used = getattr(self, "_mull_boxes_used", 0)
        for key, pane in self._panes.items():
            try:
                if key.startswith("mull"):
                    idx = self._mull_index(key)
                    visible = show and getattr(self, "_mull_needed", False) and 0 <= idx < used
                else:
                    visible = show
                if visible:
                    pane["win"].deiconify()
                    pane["win"].attributes("-topmost", True)
                    self._fit_pane(key)
                else:
                    pane["win"].withdraw()
            except tk.TclError:
                pass

    def _bump_alpha(self, delta: float) -> None:
        self.alpha = round(max(0.35, min(1.0, self.alpha + delta)), 2)
        self.root.attributes("-alpha", self.alpha)
        for pane in self._panes.values():
            try:
                pane["win"].attributes("-alpha", self.alpha)
            except tk.TclError:
                pass
        self._persist()

    def _bump_font(self, delta: int) -> None:
        self.font_size = max(FONT_MIN, min(FONT_MAX, self.font_size + delta))
        self._last_sig = None
        self._persist()

    def _toggle_collapse(self) -> None:
        self.collapsed = not self.collapsed
        self._render_collapsed()
        self._persist()

    def _persist(self) -> None:
        # 合并写：_toggle_section 存的 collapsed_sections 不能被这里覆盖掉
        # 拖动改的是 _panes 里的 pos，写盘前先同步回 _deck_pos
        if "deck" in self._panes:
            self._deck_pos = tuple(self._panes["deck"]["pos"])
        for key in self._panes:
            if key.startswith("mull"):
                idx = self._mull_index(key)
                if 0 <= idx < len(self._mull_pos):
                    # auto 的坐标是算出来的，存成手动位置会让下一局换张数也永不重排
                    if idx < len(self._mull_auto) and self._mull_auto[idx]:
                        self._mull_pos[idx] = [-1, -1]
                    else:
                        self._mull_pos[idx] = list(self._panes[key]["pos"])
        data = _load_state()
        data.update({
            "x": self.pos[0], "y": self.pos[1], "w": self.width, "layout": LAYOUT_VERSION,
            "mull_layout": MULL_LAYOUT_VERSION,
            "alpha": self.alpha, "font_size": self.font_size, "collapsed": self.collapsed,
            "bg_mode": self.bg_mode,
            "right_x": self._deck_pos[0], "right_y": self._deck_pos[1],
        })
        for i in range(MULL_COUNT):
            pos = self._mull_pos[i] if i < len(self._mull_pos) else [-1, -1]
            data[f"mull{i}_x"] = pos[0]
            data[f"mull{i}_y"] = pos[1]
        _save_state(data)

    def _popup_menu(self, event: tk.Event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _tick(self) -> None:
        if self._in_fit:            # 正在量尺寸，这一拍跳过，避免递归
            self.root.after(320, self._tick)
            return
        # 读日志/热键属于数据层：客户端重写日志时读失败是暂时的，
        # 只记一行，别把窗口判成「渲染坏了」（连切三帧才切红条）。
        try:
            self._check_hotkey()
            # 游戏有时会把自己顶到最前，定期重申一次置顶（很便宜）
            self._topmost_ticks = getattr(self, "_topmost_ticks", 0) + 1
            if self._topmost_ticks % 6 == 0:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
            state, switched = self.manager.poll()
        except Exception as exc:
            self._log(f"data error: {exc}")
            self.root.after(320, self._tick)
            return
        try:
            if state is not None or switched:
                self._update(state or GameState(self.cards))
            elif getattr(self, "_last_state", None) is not None and (
                time.time() - getattr(self, "_last_render", 0) > 1.0
            ):
                # 日志停了也要继续走：否则「对局结束 8 秒后收起」这类
                # 靠时间推进的逻辑永远不会触发，面板就停在「对局中」
                self._update(self._last_state)
            self._drain_ai_results()
            self._fail_streak = 0
            if self._render_broken:
                self._render_broken = False
                self.bar_label.config(fg=MUTED)
                self._last_sig = None
        except Exception as exc:  # 单帧出错不能让窗口崩掉
            import traceback as _tb
            self._log(f"tick error: {exc}\n" + _tb.format_exc(limit=15))
            self._fail_streak = getattr(self, "_fail_streak", 0) + 1
            # 连续失败说明画面已经冻住了：与其让你以为在打，不如直接说坏了
            self._last_error = str(exc)
            if self._fail_streak >= 3 and not getattr(self, "_render_broken", False):
                self._render_broken = True
                self._show_render_error()
        self.root.after(320, self._tick)

    def _show_render_error(self) -> None:
        """画面卡死时把细条变成错误提示，并按 F8 可恢复。"""
        try:
            self.bar_label.config(text="渲染出错，按 F8 重载", fg=RED)
            if not self.collapsed:
                # 出错就收成细条，别翻出旧复盘再挂上去
                self.collapsed = True
                self._render_collapsed()
            self.bar_label.config(text="渲染出错，按 F8 重载", fg=RED)
            self._log("连续渲染失败，已切到错误提示")
        except Exception as exc:
            self._log(f"render error fallback failed: {exc}")

    def _start_fx(self) -> None:
        try:
            self.root.after(80, self._fx_tick)
        except Exception:
            pass

    def _fx_tick(self) -> None:
        if getattr(self, "_quitting", False):
            return
        p = pulse(time.monotonic() - self._pulse_start)
        # 每帧重画会销毁旧控件：列表随时可能被清空，先拷一份再改色
        for widget, kind in list(getattr(self, "_fx_targets", [])):
            try:
                color = (mix_color(RED, RED_HI, p) if kind == "lethal"
                         else mix_color(GOLD, GOLD_HI, p))
                widget.configure(fg=color)
            except (tk.TclError, AttributeError):
                pass            # 控件已被这一帧重画销毁，下一帧会重新登记
        self._start_fx()

    def _check_hotkey(self) -> None:
        try:
            pressed = bool(ctypes.windll.user32.GetAsyncKeyState(0x77) & 0x8000)  # VK_F8
        except Exception:
            return
        if pressed and not self._f8_down:
            self._f8_down = True
            if getattr(self, "_render_broken", False):
                # F8 当作「重载」：清掉失败计数，强制下一帧重画
                self._render_broken = False
                self._fail_streak = 0
                self._soft_failures = 0
                self._soft_failure_kinds.clear()
                self._last_sig = None
                self.bar_label.config(text="等待对局", fg=MUTED)
            elif self.root.state() == "withdrawn":
                self.root.deiconify()
                self.root.attributes("-topmost", True)
                if not self.collapsed:
                    self._sync_panes_visibility()
            else:
                self.root.withdraw()
                for pane in self._panes.values():
                    try:
                        pane["win"].withdraw()
                    except tk.TclError:
                        pass
        elif not pressed:
            self._f8_down = False

    def _reset_for_new_game(self) -> None:
        """新一局开始：上局的临时状态全部作废。"""
        self._effect_done.clear()
        self._case_buf = []
        self._cases_flushed = False
        self._ai_conv = ai_mod.Conversation(ai_mod.ROUTE_SYSTEM, keep=ai_mod.KEEP_TURNS)
        self._ai_result = None               # 上局还没送到的 AI 结果别贴到新局
        self._ai_turn = None                 # 「本回合已问过」也只属于一局
        self._last_review = None             # 上局复盘不再常驻
        self._review_deadline = None         # 展示窗口按局清零
        self._last_review_shown = False      # 局末回到待机时重画一次复盘
        self._mull_seen_in_mulligan = False  # 新局重新判断有没有留牌阶段
        self._mull_boxes_used = 0
        self._pending_notice = ""            # 上局的「已复制」提示别带到新局
        self._pending_notice_key = None

    def _update(self, st: GameState) -> None:
        # 新局判定：日志 watcher 每局重建 GameState，回放循环也会换对象；
        # 回放里原地的 create_game 靠 _create_ts 变化兜住。不能只挂 mulligan——
        # 半途接入或日志静止时拿不到留牌阶段，第二局就不会重置，复盘线程不再起。
        game_ts = str(getattr(st, "_create_ts", "") or "")
        new_game = self._last_state is not st or game_ts != self._last_game_ts
        self._last_state = st
        self._last_game_ts = game_ts

        self._last_render = time.time()
        snap = self.advisor.snapshot(st)
        snap["demo"] = self.manager.is_demo
        self._last_snap = snap
        self._cur_turn = int(snap.get("turn") or 0)
        if new_game:
            self._reset_for_new_game()

        phase = snap.get("phase")
        now = time.time()
        if phase == "game_over":
            self._game_over_since = self._game_over_since or now
            self._flush_cases(snap)     # 案例入库不依赖 AI，AI 关着也要记
            if self._review_deadline is None:
                # 只认刚结束这一局：文件里已写好本局复盘，开一个限时展示窗口
                self._last_review = self._load_last_review()
                self._last_review_shown = False
                self._review_deadline = now + REVIEW_DISPLAY_SECS
        else:
            self._game_over_since = None

        idle = phase in (None, "idle") or (
            phase == "game_over" and self._game_over_since and now - self._game_over_since > 8
        )
        self._sync_bar("等待对局" if idle else "对局中")
        if idle:
            review_open = (
                self._last_review
                and self._review_deadline is not None
                and now < self._review_deadline
            )
            if review_open:
                if not self._last_review_shown:
                    self._last_review_shown = True
                    self._render_last_review()
                return
            if not self.collapsed:
                self.collapsed = True
                self._render_collapsed()
            return
        if not idle and self.collapsed:
            self.collapsed = False
            self._render_collapsed()      # 必须重排：否则细条不下架、面板不 pack
            self._last_sig = None
        if self.collapsed:
            self._sync_bar("等待对局" if idle else "对局中")
            return

        sig = self._signature(snap)
        if sig == self._last_sig:
            return
        self._last_sig = sig
        self._render(snap)

    def _signature(self, snap: dict[str, Any]) -> tuple:
        """只放「渲染真读的字段」：漏了面板停在旧值，多了抖动白重绘。

        end_turn_seq / review / mana 只在 advice_log 与 AI prompt 里用，
        _render 的 _advice_sig 仍读它们，这里摘掉不影响建议作废。
        """
        pred = snap.get("prediction") or {}
        adv = snap.get("advice") or {}
        mul = snap.get("mulligan") or {}
        our = snap.get("our") or {}
        opp = snap.get("opp") or {}
        weapon = our.get("weapon") or {}
        return (
            self.font_size,
            snap.get("phase"), snap.get("turn"), snap.get("is_our_turn"),
            snap.get("turn_known"), snap.get("turn_ending"),
            pred.get("name"), round(float(pred.get("confidence") or 0), 2),
            tuple((c.get("name"), round(float(c.get("confidence") or 0), 2))
                  for c in (pred.get("candidates") or [])[:3]),
            # 风险/证据/关键牌这些字段界面不画，抖动会白白触发整窗重绘
            tuple(line.get("title") for line in (adv.get("lines") or [])),
            adv.get("lethal"),
            snap.get("warning"),
            tuple(r.get("name") for r in (mul.get("advice") or [])),
            opp.get("class_cn"),
            # 对战信息两行：血量/护甲/手牌/牌库/场攻（随从 atk + 武器 atk·耐久）
            tuple((s.get("health"), s.get("armor"), s.get("hand_count"),
                   s.get("deck_count"), s.get("deck_estimated"))
                  for s in (our, opp)),
            tuple((m.get("id"), m.get("atk"), m.get("hp")) for m in (our.get("board") or [])),
            (weapon.get("atk"), weapon.get("durability")),
            tuple(h.get("id") for h in (our.get("hand") or [])),
            tuple((m.get("id"), m.get("atk")) for m in (opp.get("board") or [])),
            # 发现抉择 / 克苏恩 / 被动计数：变了就得画出（或撤掉）对应区块
            tuple(str(o.get("name")) for o in ((snap.get("choice") or {}).get("options") or [])),
            (snap.get("cthun") or {}).get("count"),
            (snap.get("passive") or {}).get("played"),
            (snap.get("deck") or {}).get("left"),
            tuple((c.get("id"), c.get("count")) for c in ((snap.get("deck") or {}).get("cards") or [])),
            # SECRET 区三类：任务进度、奥秘数变化都要触发重绘，否则面板停在旧值
            tuple(
                (len(s.get("secrets") or []),
                 tuple((q.get("name"), q.get("progress"), q.get("total"))
                       for q in (s.get("quests") or [])),
                 tuple(o.get("name") for o in (s.get("ongoing") or [])))
                for s in (our, opp)
            ),
        )

    def _log(self, text: str) -> None:
        logutil.log(text)

    def _note_soft_failure(self, kind: str, exc: BaseException) -> None:
        """兜住异常时记一笔：面板要能看出「有东西坏了」，不能静默。"""
        self._soft_failures += 1
        self._soft_failure_kinds[kind] = self._soft_failure_kinds.get(kind, 0) + 1
        self._log(f"soft failure [{kind}]: {type(exc).__name__}: {exc}")

    def _sync_bar(self, text: str) -> None:
        """状态栏带上被兜住的异常数：别让面板停在上一帧还看着正常。"""
        if self._render_broken:
            return                      # 渲染崩了有红条，别把它冲掉
        if self._soft_failures:
            self.bar_label.config(text=f"{text} · 异常 {self._soft_failures}", fg=YELLOW)
        else:
            self.bar_label.config(text=text)

    def quit(self) -> None:
        if getattr(self, "_quitting", False):
            return
        self._quitting = True
        try:
            self.pos = (self.root.winfo_x(), self.root.winfo_y())
        except tk.TclError:
            pass
        self._persist()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.mainloop()

_MUTEX_NAME = "Local\\HearthstoneAIAssistantOverlay"
ERROR_ALREADY_EXISTS = 183

def _acquire_single_instance() -> tuple[bool, int | None]:
    """用命名互斥体保证只有一个悬浮窗。

    没有这道锁的话，双击两次就会开两个窗口（实测确实会发生），
    而且两个窗口都写同一个 window.json，位置互相打架。
    """
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        if not handle:
            return True, None
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            return False, handle
        return True, handle
    except Exception:
        return True, None

def _focus_existing() -> bool:
    """把已经在跑的那个窗口提到最前。"""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, "炉石 AI 助手")
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, 9)          # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False

def main(*, demo: bool = False, log_path: Path | None = None) -> int:
    ok, mutex = _acquire_single_instance()
    if not ok:
        if not _focus_existing():
            try:
                messagebox.showinfo("炉石 AI 助手", "助手已经在运行了，屏幕上应该能找到那个窗口。\n"
                                                 "如果看不见，按 F8 试试。")
            except Exception:
                pass
        return 0

    cards = cards_mod.load()
    # Decks.log 落盘只在这儿做：窗口开着时后台慢慢同步，别拖住启动
    def _sync_decks() -> None:
        try:
            n = decks_mod.sync(cards)
            if n:
                logutil.log(f"Decks.log 同步了 {n} 套卡组")
        except OSError as exc:
            logutil.log(f"Decks.log 同步失败：{exc}")

    threading.Thread(target=_sync_decks, daemon=True).start()
    if not len(cards):
        try:
            messagebox.showerror("炉石 AI 助手", "卡牌库为空。请先运行：\n\npython -m hsai cards --update")
        except Exception:
            pass
        return 2
    try:
        overlay = Overlay(cards, demo=demo, log_path=log_path)
        overlay._mutex = mutex  # 持有到进程结束
        overlay.run()
    except Exception as exc:  # 无控制台启动时，至少让用户看到原因
        try:
            messagebox.showerror("炉石 AI 助手 启动失败", f"{exc}\n\n详细日志：data\\hsai.log")
        except Exception:
            print(exc, file=sys.stderr)
        return 1
    return 0
