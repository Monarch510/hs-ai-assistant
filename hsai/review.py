"""实战复盘：把「这一局哪里能做得更好」变成可验证的事实。

只做第一层——**事实层**。不猜你当时在想什么，只比对日志里确定发生过的事：

  · 有斩杀没斩：当回合最大打脸伤害够杀死对面，但回合结束时对面还活着
  · 手牌溢出：手牌 10 张时还在过牌（会烧牌）

为什么不做「建议采纳率」和「自动调权重」：样本太少时那是拟合噪声，
而且你的操作不等于最优，拿它训练只会把现有习惯固化。先让事实说话。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .cards import CLASS_CN
from .logutil import log
from .paths import GAMES_DIR, GAMES_JSONL
from . import effects_pending

GAMES_PATH = GAMES_JSONL  # legacy 单文件，只给 migration/旧调用兜底




@dataclass
class TurnRecord:
    turn: int
    lethal_available: bool = False
    lethal_damage: int = 0
    mana_left: int = 0
    playable: int = 0
    hand: int = 0
    our_hp: int = 30
    our_armor: int = 0  # 护甲单独记，复盘里血/甲要分开看
    opp_hp: int = 30
    opp_armor: int = 0
    advice: str = ""
    killed: bool = False
    actions: list[str] = field(default_factory=list)        # 我方本回合实际动作
    opp_actions: list[str] = field(default_factory=list)    # 对手本回合出的牌
    advice_detail: list[str] = field(default_factory=list)  # 当回合前 3 条建议
    discovers: list[dict[str, Any]] = field(default_factory=list)
    hero_targets: list[dict[str, Any]] = field(default_factory=list)
    board: dict[str, Any] | None = None                       # 回合开始时的场面快照


@dataclass
class GameRecord:
    ts: str = ""
    result: str = ""
    our_class: str = ""
    opp_class: str = ""
    turns: list[dict[str, Any]] = field(default_factory=list)
    mulligan: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"ts": self.ts, "result": self.result, "our_class": self.our_class,
                "opp_class": self.opp_class, "turns": self.turns,
                "mulligan": self.mulligan}


def summarize(game: dict[str, Any]) -> list[str]:
    """把一局记录变成「人话」的结论，最多 5 条。"""
    out: list[str] = []
    turns = game.get("turns") or []
    missed = [t for t in turns if t.get("lethal_available") and not t.get("killed")]
    # 对手认输收场那一回合，斩不斩都已经赢了：这回合标了 lethal 却没打出去
    # 是假信号，不该再念叨。更早的回合照样报。
    if missed and game.get("result") == "win":
        last = turns[-1]
        if last.get("lethal_available") and not last.get("killed"):
            missed = [t for t in missed if t is not last]
    if missed:
        names = "、".join(f"第 {t['turn']} 回合（{t['lethal_damage']} 点）" for t in missed[:3])
        out.append(f"有斩杀没斩：{names}")
    over = [t for t in turns if (t.get("hand") or 0) >= 10]
    if over:
        names = "、".join(f"第 {t['turn']} 回合" for t in over[:3])
        out.append(f"手牌已满：{names}（10 张时再过牌会烧牌）")
    # 空过回合：手里有能打的牌却没出牌。第 1 回合和赢了的那回合不算；
    # 赢局的最后一回合可能对手提前投降，根本没轮到我们出牌。
    last_turn = turns[-1].get("turn") if turns else None
    won = game.get("result") == "win"
    idle = [t for t in turns
            if (t.get("playable") or 0) > 0 and not t.get("actions")
            and not t.get("killed") and t.get("turn", 0) > 1
            and not (won and t.get("turn") == last_turn)]
    if idle:
        names = "、".join(f"第 {t['turn']} 回合" for t in idle[:3])
        out.append(f"空过回合：{names}（有可打的牌但没出牌）")
    # 英雄技能打高血随从：伤害打不死还去点，等于白给一回合节奏
    waste = []
    for t in turns:
        for h in t.get("hero_targets") or []:
            if h.get("target_is_hero"):
                continue
            dmg, hp = int(h.get("damage") or 0), int(h.get("target_hp") or 0)
            if dmg and hp > dmg:
                waste.append(f"第 {t['turn']} 回合打 {h.get('target_name')}"
                             f"（剩 {hp} 血只造成 {dmg} 点）")
    if waste:
        out.append("英雄技能浪费：" + "；".join(waste[:3]))
    diff = _mulligan_diff(game.get("mulligan") or {})
    if diff:
        out.append(diff)

    if not out:
        out.append("没有发现明显的低级失误（没有漏掉斩杀）")
    return out[:5]


def _mulligan_diff(mul: dict[str, Any]) -> str:
    """实际留牌和引擎建议不一致时给一句，一致就不提。"""
    advice = mul.get("advice") or []
    kept = {h.get("id") for h in (mul.get("kept") or [])}
    if not advice or not kept:
        return ""
    names = {e.get("id"): e.get("name") for e in advice}
    suggest = {e.get("id") for e in advice if e.get("action") == "keep"}
    extra = [names.get(i, i) for i in kept - suggest]
    missed = [names.get(i, i) for i in suggest - kept]
    if not extra and not missed:
        return ""
    bits = []
    if extra:
        bits.append("你留了 " + "、".join(str(x) for x in extra))
    if missed:
        bits.append("引擎建议留 " + "、".join(str(x) for x in missed))
    return "留牌与引擎不同：" + "；".join(bits) + "（仅供参考，不是错）"


def game_file_name(record: "GameRecord | dict[str, Any]") -> str:
    """一局一个文件：Windows 文件名不能带冒号，用 ts 换 '-' 当主键。"""
    ts = str((record.ts if hasattr(record, "ts") else record.get("ts")) or "")
    ts = ts.replace(":", "-") or datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    return f"{ts}.json"


def append_game(record: GameRecord, path: Path | None = None) -> None:
    try:
        if path is not None:
            # 兼容旧调用：传了 path 就按 jsonl 追加
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record.as_dict(), ensure_ascii=False) + "\n")
            return
        target = GAMES_DIR / game_file_name(record)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(record.as_dict(), ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        tmp.replace(target)
    except OSError as exc:
        log(f"append_game 写盘失败：{type(exc).__name__}: {exc}")


def render_work_order(rev: dict[str, Any], rows: list[dict[str, Any]] | None = None,
                      cards_db: Any = None) -> str:
    """把一局复盘 + 待补牌拼成一份给 DSH 的工作单。"""
    if not rev and not rows:
        return ""
    lines = [WORK_ORDER_HEAD]
    if rev:
        lines += ["", "【素材一】本局事实"] + _facts_block(rev)
    if rows:
        lines += ["", "【素材二】待补牌", effects_pending.build_prompt(rows, cards_db)]
    lines += ["", WORK_ORDER_TAIL]
    return "\n".join(lines)


WORK_ORDER_HEAD = (
    "【任务】\n"
    "先写这局的打法复盘，必须回答：输在哪、留牌对不对、分歧回合哪边更对、\n"
    "发现三选一选得对不对、下次具体怎么改。然后处理代码：\n"
    "① 待补牌：机械活，直接补规则 + 用例（优先在 parse_effect 加文本规则）；\n"
    "② 复盘里判死的引擎缺陷：能落成明确规则的才改，判断不了的只记录、不硬改。\n"
    "【验收】复盘回答完上面的问题；改动跑相关测试通过；全量测试很慢，跑前先问人。"
)

WORK_ORDER_TAIL = (
    "【自检】\n"
    "复盘里的判断都能在素材一里找到证据，找不到的标「待判」；\n"
    "只改了能落成明确规则的东西；跑的是相关测试。"
)


def _facts_block(rev: dict[str, Any]) -> list[str]:
    details = rev.get("turn_details") or []
    turns = rev.get("turns")
    if isinstance(turns, list):
        details = details or turns
        turns = len(turns)
    ts = str(rev.get("ts") or "")
    our = CLASS_CN.get(str(rev.get("our_class") or ""), str(rev.get("our_class") or "?"))
    opp = CLASS_CN.get(str(rev.get("opp_class") or ""), str(rev.get("opp_class") or "?"))
    result = {"win": "胜", "loss": "负"}.get(str(rev.get("result") or ""), "?")
    mul = rev.get("mulligan") or {}
    seat = ""
    if "is_first" in mul:
        seat = " ｜ 先手" if mul.get("is_first") else " ｜ 后手"
    out = [f"这局：{ts or '?'} ｜ {our} vs {opp} ｜ {result} ｜ {turns or '?'} 回合{seat}"]
    curve = _hp_curve(details)
    if curve:
        out.append("走势：" + curve)
    out += _mulligan_lines(mul)
    findings = [str(r) for r in (rev.get("findings") or []) if str(r).strip()]
    out.append("规则判出的事实（引擎自动判的，可复核）：")
    out += [f"- {r}" for r in findings] or ["- 无"]
    picks = _discover_lines(details)
    if picks:
        out += ["发现："] + picks
    out.append("逐回合建议 vs 实际：见下方明细（turns[].advice_detail / turns[].actions）")
    detail = f"data/games/{game_file_name({'ts': ts})}" if ts else "data/games/ 下最后一局"
    out.append(f"明细：{detail}；留牌见同条 mulligan 字段")
    return out


def _nm(x: dict[str, Any]) -> str:
    name = str(x.get("name") or "未知")
    cost = x.get("cost")
    return f"{name}({cost})" if cost is not None else name


def _hp_curve(details: list[dict[str, Any]]) -> str:
    def point(t: dict[str, Any]) -> str:
        oa, pa = int(t.get("our_armor") or 0), int(t.get("opp_armor") or 0)
        # 旧记录没有护甲字段，仍按血/血格式输出
        if "our_armor" not in t and "opp_armor" not in t:
            return f"{t.get('our_hp')}/{t.get('opp_hp')}"
        return f"{t.get('our_hp')}+{oa}/{t.get('opp_hp')}+{pa}"

    pts: list[str] = []
    last = -99
    for t in details:
        turn = int(t.get("turn") or 0)
        if turn - last >= 2:
            pts.append(f"T{turn} {point(t)}")
            last = turn
    if details and int(details[-1].get("turn") or 0) != last:
        t = details[-1]
        pts.append(f"T{t.get('turn')} {point(t)}")
    return " · ".join(pts)


def _mulligan_lines(mul: dict[str, Any]) -> list[str]:
    hand = mul.get("hand") or []
    if not hand:
        return []
    kept_marks = {h.get("eid") or h.get("id") or h.get("name") for h in mul.get("kept") or []}
    kept, tossed = [], []
    for h in hand:
        (kept if (h.get("eid") or h.get("id") or h.get("name")) in kept_marks else tossed).append(h)
    out = ["留牌：起手 " + "、".join(_nm(h) for h in hand)]
    out.append("      保留 " + ("、".join(_nm(h) for h in kept) or "无")
               + "；换掉 " + ("、".join(_nm(h) for h in tossed) or "无"))
    advice = mul.get("advice") or []
    if advice:
        keep = "、".join(_nm(e) for e in advice if e.get("action") == "keep") or "无"
        toss = "、".join(_nm(e) for e in advice if e.get("action") == "toss") or "无"
        out.append(f"      引擎建议 保留 {keep}；换掉 {toss}")
    return out


def _discover_lines(details: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for t in details:
        for d in t.get("discovers") or []:
            opts = " / ".join(dict.fromkeys(
                str(o.get("name") or "?") for o in d.get("options") or []))
            picked = "、".join(str(o.get("name") or "?") for o in d.get("picked") or [])
            out.append(f"- T{t.get('turn')} {d.get('source') or '发现'} → "
                       f"{picked or '?'}（选项：{opts or '?'}）")
    return out[:8]


def load_games(path: Path | None = None) -> list[dict[str, Any]]:
    """一局一个文件；传 path 时仍按 legacy jsonl 读（旧数据/测试用）。"""
    if path is not None:
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return rows
    if not GAMES_DIR.exists():
        return []
    rows = []
    for f in sorted(GAMES_DIR.glob("*.json")):
        try:
            row = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log(f"load_games 跳过坏文件 {f.name}：{type(exc).__name__}: {exc}")
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def latest_game() -> dict[str, Any] | None:
    games = load_games()
    return games[-1] if games else None
