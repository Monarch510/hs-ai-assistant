"""上一局复盘展示：读 data/last_review.json 画出来。"""

from __future__ import annotations

import tkinter as tk

import json

from . import cards as cards_mod
from . import effects_pending
from . import model as model_mod
from . import review as review_mod
from .ui_theme import FONT, GOLD, MUTED, PANEL, TEXT, TEXT_SOFT


class ReviewPanel:
    """上一局复盘。Overlay 继承它。"""

    def _load_last_review(self) -> dict | None:
        try:
            # 这个路径被 tests/_ui_support.py 在 ui 模块上改道到临时目录，
            # 所以必须运行时回查 ui.LAST_REVIEW_JSON，不能拿 import 时的副本
            from . import ui
            path = ui.LAST_REVIEW_JSON
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def _render_last_review(self) -> None:
        """等待对局时展示上一局的复盘。"""
        # 对战信息是常驻控件，跟 _render 同款只 forget 不 destroy，
        # 否则复盘那几十秒里血量/手牌/预判整块消失，动效目标还泄漏
        battle_box = getattr(self, "_battle_box", None)
        for child in self.body.winfo_children():
            if battle_box is not None and child is battle_box:
                child.pack_forget()
            else:
                child.destroy()
        rev = self._last_review or {}
        inner = self._section("上一局", "复盘")
        cn = lambda x: cards_mod.CLASS_CN.get(str(x or ""), str(x or "?"))
        # 对局结束后客户端会清掉英雄信息，职业经常是「未知」——那就不显示
        _our_c = cn(rev.get('our_class'))
        _opp_c = cn(rev.get('opp_class'))
        parts = []
        if "?" not in _our_c and "?" not in _opp_c and "未知" not in (_our_c + _opp_c):
            parts.append(f"{_our_c} vs {_opp_c}")
        if rev.get("result"):
            parts.append("胜" if rev["result"] == "win" else "负")
        if rev.get("turns"):
            parts.append(f"{rev['turns']} 回合")
        head = " · ".join(parts)
        tk.Label(inner, text=head, bg=PANEL, fg=TEXT,
                 font=(FONT, self.font_size, "bold"), anchor="w", justify="left",
                 wraplength=self.width - 46).pack(fill="x", pady=(0, 3))
        rows = [r for r in (list(rev.get("findings") or [])
                            + list(rev.get("issues") or []))
                if str(r).strip() and "未建模" not in str(r)]
        if not rows:
            rows = ["上一局没有可复盘的记录"]
        for line in rows[:5]:
            tk.Label(inner, text=str(line), bg=PANEL, fg=TEXT_SOFT,
                     font=(FONT, self.font_size - 1), anchor="w", justify="left",
                     wraplength=self.width - 46).pack(fill="x", pady=1)
        self._render_pending_line(inner)

        tk.Label(inner, text="开一局后这里会自动切换到对局信息", bg=PANEL, fg="#5b636e",
                 font=(FONT, self.font_size - 3), anchor="w").pack(fill="x", pady=(6, 0))
        self.collapsed = False
        self._render_collapsed()      # 必须调用：它负责把 panel 真正 pack 上去

    def _review_material(self) -> str:
        """本局复盘的工作单；没有上一局时返回空串。"""
        return review_mod.render_work_order(self._last_review or {}, [])

    def _pending_key(self, rows) -> tuple:
        """提示描述的那份内容 = 有没有本局复盘 + 待补哪些牌；变了提示就作废。"""
        return (bool(self._last_review),
                tuple(sorted(str(r.get("id") or r.get("name")) for r in rows)))

    def _render_pending_line(self, parent) -> None:
        """待补规则的牌 / 本局复盘工作单：一行计数 + 一个「去 DSH 处理」。

        明细不在这儿展开 —— 一项项列出来会把复盘挤满，看的人先知道「有几项」。
        """
        try:
            rows = effects_pending.load_pending(self._pending_path(), prune=True,
                                                cards_db=self.cards)
        except OSError:
            rows = []
        has_review = bool(self._last_review)
        # 「已复制复盘工作单…」是一次性确认，只在它描述的那份内容还在时显示
        if (getattr(self, "_pending_notice", "")
                and self._pending_key(rows) != getattr(self, "_pending_notice_key", None)):
            self._pending_notice = ""
        if not rows and not has_review:
            return
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(4, 0))
        bits = []
        if has_review:
            bits.append("本局复盘")
        if rows:
            bits.append(f"{len(rows)} 张牌的效果引擎认不出")
        tk.Label(row, text="有 " + "、".join(bits), bg=PANEL, fg="#e3b341",
                 font=(FONT, self.font_size - 2), anchor="w",
                 wraplength=self.width - 120).pack(side="left")
        btn = tk.Label(row, text="去 DSH 处理", bg=PANEL, fg=GOLD, cursor="hand2",
                       font=(FONT, self.font_size - 2, "bold"))
        btn.pack(side="right", padx=(6, 0))
        btn.bind("<Button-1>", lambda _e: self._copy_dsh_prompt(rows))
        notice = getattr(self, "_pending_notice", "")
        if notice:
            tk.Label(parent, text=notice, bg=PANEL, fg=TEXT_SOFT,
                     font=(FONT, self.font_size - 3), anchor="w",
                     wraplength=self.width - 46).pack(fill="x", pady=(2, 0))

    def _pending_path(self):
        """待补清单落点。测试在 ui 模块上改道，所以运行时回查。"""
        from . import ui
        return getattr(ui, "EFFECTS_PENDING_JSONL", effects_pending.PENDING_PATH)

    def _copy_dsh_prompt(self, rows) -> None:
        """把本局复盘工作单（含待补牌卡面）复制到剪贴板，让人自己粘到 DSH。"""
        # 常驻 UI 内存里可能还是旧效果表，新补的规则不 reload 就一直判未知、清不掉
        model_mod.reload_effect_table()
        try:
            rows = effects_pending.load_pending(self._pending_path(), prune=True,
                                                cards_db=getattr(self, "cards", None))
        except OSError:
            rows = []
        prompt = review_mod.render_work_order(
            self._last_review or {}, rows, getattr(self, "cards", None))
        if not prompt:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(prompt)
        except tk.TclError:
            self._pending_notice = "复制失败，请手动复制清单"
            self._log("DSH 复盘内容复制到剪贴板失败")
        else:
            self._pending_notice = f"已复制复盘工作单（待补 {len(rows)} 张），打开 DSH 按 Ctrl+V 粘贴"
            self._log("DSH 复盘内容已复制到剪贴板")
        self._pending_notice_key = self._pending_key(rows)
        self._render_last_review()   # 复盘期 _tick 只画一次，得自己重画才能看到结果
