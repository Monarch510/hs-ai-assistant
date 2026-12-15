"""炉石盒子卡组同步：把「最近 N 天、标准模式、每职业 top 流派」落进原型库。

网络层（fetch_recent）和纯函数层（parse_payload / parse_todeck / aggregate）分开，
纯函数不联网，能用内联假数据测试。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from .cards import CLASS_CN, CardDB
from .meta_types import Archetype, _cards_to_json

DEFAULT_URL = "http://lushi-app.gameyw.netease.com/json/pm20835.js"

# job（盒子数字职业）-> 本地英文枚举。实测交叉核对 liupai 前缀与 title 得到。
JOB_CLASS = {
    "01": "WARRIOR", "02": "SHAMAN", "03": "ROGUE", "04": "PALADIN",
    "05": "HUNTER", "06": "DRUID", "07": "WARLOCK", "08": "MAGE",
    "09": "PRIEST", "10": "DEMONHUNTER", "11": "DEATHKNIGHT",
}
_CN_CLASS = {cn: en for en, cn in CLASS_CN.items()}
# 盒子页面简称：盗贼=ROGUE、萨满=SHAMAN（本地枚举叫萨满祭司）、DK/死骑=DEATHKNIGHT。
# 盒子里的 liupai 常带「德鲁伊-快攻」这类前缀，要按长度降序匹配，
# 免得「死亡骑士」先被「死亡」之类的短名截断。
_CN_CLASS.update({"盗贼": "ROGUE", "萨满": "SHAMAN",
                  "DK": "DEATHKNIGHT", "死骑": "DEATHKNIGHT"})
_CLASS_PREFIXES = sorted(_CN_CLASS.items(), key=lambda kv: -len(kv[0]))
_CLASS_ORDER = ("WARRIOR", "DEMONHUNTER", "DRUID", "HUNTER", "MAGE", "PALADIN",
                "PRIEST", "ROGUE", "SHAMAN", "WARLOCK")

_PREFIX_RE = re.compile(r"^[^\-]+")
VALID_DECK_SIZES = {30, 40}


def _style_of(entry: dict[str, Any]) -> str:
    """取流派名：`<职业>-<流派>` 剥掉职业前缀，无前缀的保留；空串归「其他」。"""
    liupai = str((entry.get("deckString") or {}).get("liupai") or "").strip()
    head, sep, tail = liupai.partition("-")
    name = tail.strip() if sep and head.strip() in _CN_CLASS else liupai
    return name or "其他"


def _fetch_bytes(start: int, end: int, url: str) -> bytes:
    """带 Range 读一块。网络异常抛 OSError，由 CLI 兜底。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0",
        "Range": f"bytes={start}-{end}",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - 固定域名
        return resp.read()


def fetch_recent(cutoff: datetime, *, max_bytes: int = 64 * 1024 * 1024,
                 chunk: int = 4 * 1024 * 1024, url: str = DEFAULT_URL,
                 _fetch: Callable[[int, int, str], bytes] | None = None
                 ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """按 Range 分块读取盒子数据，边读边解析，最早 time 早于 cutoff 即停。

    返回 (entries, stats)。stats 含 bytes / entries / chunks / oldest / newest。
    `_fetch` 仅供测试注入假网络层。
    """
    fetch = _fetch or _fetch_bytes
    cutoff_s = cutoff.strftime("%Y-%m-%d %H:%M:%S")
    entries: list[dict[str, Any]] = []
    seen: set[int] = set()  # 分块首对象会横跨边界被重复解析，按 cipher 去重
    total = 0
    oldest = newest = ""
    chunks = 0

    for start in range(0, max_bytes, chunk):
        end = min(start + chunk - 1, max_bytes - 1)
        raw = fetch(start, end, url)
        chunks += 1
        total += len(raw)
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        batch = [e for e in parse_payload(text) if e.get("cipher") not in seen]
        for e in batch:
            seen.add(e.get("cipher") or id(e))
        entries.extend(batch)
        for entry in batch:
            t = str(entry.get("time") or "")
            if not t:
                continue
            if not newest or t > newest:
                newest = t
            if not oldest or t < oldest:
                oldest = t
        if oldest and oldest < cutoff_s:
            break
        if len(raw) < chunk:  # 服务器提前结束（文件到尾）
            break

    stats = {
        "bytes": total,
        "entries": len(entries),
        "chunks": chunks,
        "oldest": oldest,
        "newest": newest,
    }
    return entries, stats


def parse_payload(text: str) -> list[dict[str, Any]]:
    """从盒子 JS 文本里取所有**完整**顶层对象。

    从任意位置扫描（分块可能从对象中间开始）：depth 0→1 记起点，
    1→0 收对象；depth 为 0 时遇到 `}`（上一块的尾巴）直接忽略。
    只收完整对象；正常文本里的坏 JSON 抛 ValueError，分块落在字符串里的残片除外。

    普通文本输入从数组头开始；Range 分块会落在任意位置（包括字符串中间），
    用 `let head = text.lstrip()` 判断：不是从 var/[/{ 开头就当落在字符串里，
    直到遇到下一个 `"` 才重新对齐，否则 `{...}` 字符串内容会被错认成对象边界。
    没有 `[` 的分块（数组头不在本块）是正常情况，返回 []。
    """
    if "[" not in text:
        return []  # 分块里没有数组头是正常情况
    out: list[dict[str, Any]] = []
    depth = 0
    head = text.lstrip()
    started_mid_str = not head.startswith(("var ", "[", "{"))
    in_str = started_mid_str
    escaped = False
    obj_start: int | None = None
    for i, ch in enumerate(text):
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                obj_start = i
            depth += 1
        elif ch == "}":
            if depth == 0:
                continue  # 分块起点落在对象中间，先丢掉这个残尾
            depth -= 1
            if depth == 0 and obj_start is not None:
                # 分块起点落在字符串里时，扫到的 `{...}` 残片不是真对象，忽略。
                try:
                    obj = json.loads(text[obj_start:i + 1])
                except ValueError:
                    if not started_mid_str:  # 正常文本里坏 JSON 必须报错，别静默吞掉
                        raise
                    obj_start = None
                    continue
                if obj.get("cipher"):  # 盒子条目都有 cipher；假对象（如残尾闭合）跳过
                    out.append(obj)
                obj_start = None
    return out


def parse_todeck(todeck: str, db: CardDB) -> tuple[Counter[str], Counter[str]]:
    """解析 toPage：`a:2,b:1|c+d:1,...`。返回 (counts, unknown)。

    `|` / `+` 是「多卡选项 / 附加牌」分隔符，都按普通卡牌处理；
    坏段（`id:x`、`id:0`）跳过，未知 id 计数后跳过，不抛异常。
    """
    counts: Counter[str] = Counter()
    unknown: Counter[str] = Counter()
    for group in re.split(r"[,|]", todeck or ""):
        group = group.strip()
        if not group or ":" not in group:
            continue
        raw_cards, _, raw_count = group.rpartition(":")
        try:
            count = int(raw_count.strip())
        except ValueError:
            continue
        if count <= 0:
            continue
        ids = raw_cards.split("+")
        for cid in ids:
            cid = cid.strip()
            if not cid:
                continue
            if db.get(cid) is None:
                unknown[cid] += 1
                continue
            counts[cid.upper()] += count
    return counts, unknown


def _class_of(entry: dict[str, Any]) -> str:
    ds = entry.get("deckString") or {}
    liupai = str(ds.get("liupai") or "")
    prefix = _PREFIX_RE.match(liupai)
    if prefix:
        name = prefix.group(0).strip()
        for cn, en in _CLASS_PREFIXES:
            if name.startswith(cn):
                return en
    return JOB_CLASS.get(str(entry.get("job") or ""), "")


def _declared_size(todeck: str) -> int:
    """按 toPage 原串算套牌总张数，含本地卡库没有的卡（半套牌识别用）。"""
    total = 0
    for group in re.split(r"[,|]", todeck or ""):
        raw_cards, sep, raw_count = group.strip().rpartition(":")
        if not sep or not raw_cards:
            continue
        try:
            n = int(raw_count.strip())
        except ValueError:
            continue
        if n > 0:
            total += n * sum(1 for c in raw_cards.split("+") if c.strip())
    return total


def _deck_key(counts: Counter[str]) -> tuple[tuple[str, int], ...]:
    return tuple(sorted(counts.items()))


def _time_of(entry: dict[str, Any]) -> str:
    return str(entry.get("time") or "")


def aggregate(entries: list[dict[str, Any]], db: CardDB, *,
              mode: str = "标准", cutoff: datetime | None = None,
              per_class: int = 5, min_decks: int = 5,
              ) -> tuple[list[Archetype], dict[str, Any]]:
    """按（职业, liupai）聚合出原型，返回 (archetypes, report)。"""
    report: dict[str, Any] = {
        "raw": len(entries), "skipped_mode": 0, "skipped_time": 0,
        "skipped_class": 0, "skipped_size": 0, "skipped_small": 0, "kept": 0,
        "unknown": Counter(), "unknown_total": 0, "unknown_decks": set(),
        "classes": {},
    }
    cutoff_s = cutoff.strftime("%Y-%m-%d %H:%M:%S") if cutoff else None
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    class_totals: Counter[str] = Counter()  # 每职业窗口内全部标准套数，做 prior 分母
    for entry in entries:
        if str(entry.get("game_mode") or "") != mode:
            report["skipped_mode"] += 1
            continue
        t = str(entry.get("time") or "")
        if cutoff_s and t < cutoff_s:
            report["skipped_time"] += 1
            continue
        cls = _class_of(entry)
        if not cls:
            report["skipped_class"] += 1
            continue
        ds = entry.get("deckString") or {}
        raw_to_page = str(ds.get("toPage") or "")
        counts, unknown = parse_todeck(raw_to_page, db)
        report["unknown"].update(unknown)
        for cid in unknown:
            report["unknown_decks"].add(id(entry))
        if _declared_size(raw_to_page) not in VALID_DECK_SIZES:
            report["skipped_size"] += 1
            continue
        class_totals[cls] += 1
        groups[(cls, _style_of(entry))].append((entry, counts))

    archetypes: list[Archetype] = []
    by_class: dict[str, list[tuple[int, str, Counter[str]]]] = defaultdict(list)
    for (cls, style), rows in groups.items():
        n = len(rows)
        if n < min_decks:
            report["skipped_small"] += n
            continue
        # 代表性卡表：出现次数最多的精确多重集，平手取 time 最近一条。
        # 值存 (出现次数, 最近 time, 该 time 对应的卡表) —— 平手时卡表必须跟着
        # 最近那条走，不能用第一次出现的那份。
        by_key: dict[tuple, tuple[int, str, Counter[str]]] = {}
        for row, counts in rows:
            key = _deck_key(counts)
            t = _time_of(row)
            freq, recent, _ = by_key.get(key, (0, "", counts))
            by_key[key] = (freq + 1, max(recent, t), counts if t >= recent else _)
        winner = max(by_key.values(), key=lambda v: (v[0], v[1]))
        by_class[cls].append((n, style, winner[2]))

    for cls in _CLASS_ORDER:
        # 套数降序、再按流派字典序（稳定，不依赖 set 遍历顺序）。
        class_rows = sorted(by_class.get(cls, []), key=lambda r: (-r[0], r[1]))
        kept_rows = class_rows[:per_class]
        if not kept_rows:
            continue
        # prior 分母是该职业窗口内全部标准套数，不是 top-N 之和：
        # 未被 top-N 覆盖的流派占比就留在分母里，不硬塞给某个具体原型。
        total = class_totals[cls]
        for n, style, counts in kept_rows:
            share = n / total
            # 「其他」只是组内最常见的一套，不代表一个真正的流派，
            # 保留原始占比到 share，先验压到 1/10 避免它吃掉大部分判断。
            prior = share * 0.1 if style == "其他" else share
            digest = hashlib.md5(
                "|".join(f"{k}:{v}" for k, v in sorted(counts.items())).encode("utf-8")
            ).hexdigest()[:8]
            archetypes.append(Archetype(
                id=f"box_{mode}_{cls}_{digest}",
                name=style, card_class=cls, prior=prior, prior_base=prior,
                cards=dict(counts), source="box", note=f"炉石盒子 {mode} {n} 套",
                share=share,
            ))
        report["classes"][CLASS_CN.get(cls, cls)] = {
            "total": total, "top": [
                {"name": style, "decks": n, "prior": round(n / total, 4)}
                for n, style, _ in kept_rows
            ],
        }

    report["kept"] = len(archetypes)
    report["unknown_total"] = sum(report["unknown"].values())
    report["unknown_decks"] = len(report["unknown_decks"])
    return archetypes, report


def write_archetypes(archetypes: list[Archetype], meta_dir: Path, *,
                     db: CardDB | None = None, mode: str = "标准",
                     backup: bool = True,
                     now: datetime | None = None) -> Path | None:
    """落盘。backup=True 先把旧库整体移走，再清空 meta 写新文件；False 只追加。

    返回备份目录（backup=True 且有旧文件时），否则 None。所有写盘 tmp + os.replace。
    """
    meta_dir = Path(meta_dir)
    meta_dir.mkdir(parents=True, exist_ok=True)
    backup_dir = None
    if backup:
        old = sorted(meta_dir.glob("*.json"))
        if old:
            stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
            backup_dir = meta_dir.parent / f"meta_backup_{stamp}"
            backup_dir.mkdir(parents=True, exist_ok=True)
            for f in old:
                os.replace(f, backup_dir / f.name)
    entries = [(a, meta_dir / f"{a.id}.json") for a in archetypes]
    for a, path in entries:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(a.as_dict(db), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    if backup:
        keep = {p.name for _, p in entries}
        for f in meta_dir.glob("*.json"):
            if f.name not in keep:
                f.unlink()
    return backup_dir


def sync(cutoff: datetime, db: CardDB, *, days: int = 7, per_class: int = 5,
         mode: str = "标准", min_decks: int = 5, keep: bool = False,
         meta_dir: Path | None = None, url: str = DEFAULT_URL,
         max_bytes: int = 64 * 1024 * 1024, chunk: int = 4 * 1024 * 1024,
         _fetch: Callable[[int, int, str], bytes] | None = None, write: bool = True
         ) -> tuple[dict[str, Any], Path | None]:
    """组合 fetch → aggregate → write，返回 (report, backup_dir)。失败由 CLI 兜底。

    write=False 只到 aggregate（CLI 的 --dry-run）：报告照出，一个字都不落盘。
    """
    from .paths import META_DIR

    entries, stats = fetch_recent(cutoff, max_bytes=max_bytes, chunk=chunk, url=url, _fetch=_fetch)
    archetypes, report = aggregate(entries, db, mode=mode, cutoff=cutoff,
                                   per_class=per_class, min_decks=min_decks)
    report["fetch"] = stats
    report["days"] = days
    if not write:
        report["backup"] = ""
        return report, None
    backup_dir = write_archetypes(archetypes, meta_dir or META_DIR, db=db,
                                  mode=mode, backup=not keep)
    report["backup"] = str(backup_dir) if backup_dir else ""
    return report, backup_dir
