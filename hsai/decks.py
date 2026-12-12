"""读取玩家自己的卡组：从客户端的 `Decks.log` 里解析。

炉石在 `[Decks]` 日志里会把「卡组内容」整份打出来，格式是标准的：

    ### 卡组名
    # Deck ID: 9518046526
    AAECAcn1Ahap9QaCmAf1mAe...

所以自己有哪些卡组、每套 30 张是什么，**不需要手动导入**。
（对手的卡组日志里没有 —— 服务端根本不下发，只能靠打出来的牌反推。）
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterable

from . import deckcode
from .cards import CLASS_CN, CardDB
from .logwatch import find_power_log
from .paths import DECKS_DIR, OUR_DECK_JSON

_QUEUED_TS_RE = re.compile(r"^[A-Z]\s+(\d{2}:\d{2}:\d{2}\.\d+)")
_PURE_TS_RE = re.compile(r"^\d{2}:\d{2}:\d{2}(?:\.\d+)?$")


def ts_seconds(text: str) -> float | None:
    """从 Decks.log 行或纯时间串解析 HH:MM:SS.frac 为秒；格式不对返回 None。"""
    m = _QUEUED_TS_RE.match(text) or _PURE_TS_RE.match(text)
    if not m:
        return None
    stamp = m.group(1) if m.lastindex else m.group(0)
    h, mnt, sec = stamp.split(":")
    return int(h) * 3600 + int(mnt) * 60 + float(sec)

_NAME_RE = re.compile(r"^###\s*(?P<name>.+?)\s*$")
_ID_RE = re.compile(r"^#\s*Deck ID:\s*(?P<id>\d+)\s*$")
_CODE_RE = re.compile(r"^(?P<code>AA[0-9A-Za-z+/=_\-]{10,})$")
# load_queued 的行带日志时间戳前缀，id 单独捞，别按第一个 ":" 切（会切到时间戳）
_QUEUED_ID_RE = re.compile(r"#\s*Deck ID:\s*(?P<id>\d+)")


@dataclass
class SavedDeck:
    deck_id: str
    name: str
    code: str
    class_en: str
    cards: dict[str, int]  # cardId -> 张数
    summary: str = ""
    plan: dict = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    archetype: str = ""
    source: str = "log"
    queued_at: float = 0.0  # Finding Game With Deck 行的时间（秒），仅内存用，不进 to_json

    @property
    def class_cn(self) -> str:
        return CLASS_CN.get(self.class_en, self.class_en or "未知")

    @property
    def size(self) -> int:
        return sum(self.cards.values())

    def as_dict(self) -> dict:
        return {"id": self.deck_id, "name": self.name, "class": self.class_en,
                "class_cn": self.class_cn, "size": self.size,
                "source": self.source}

    def to_json(self) -> dict:
        return {
            "id": self.deck_id, "name": self.name, "class": self.class_en,
            "code": self.code, "cards": [cid for cid, n in self.cards.items() for _ in range(n)],
            "summary": self.summary,
            "plan": self.plan, "tags": self.tags, "archetype": self.archetype,
            "source": self.source,
        }


def find_decks_log() -> Path | None:
    """和 Power.log 同目录的 Decks.log（客户端把一局的所有日志放在同一个会话目录）。"""
    power = find_power_log()
    if power is None:
        return None
    for cand in (power.parent / "Decks.log", power.parent.parent / "Decks.log"):
        if cand.exists():
            return cand
    # 同一会话目录里找不到，就退到最新的会话
    root = power.parent.parent
    try:
        cands = sorted(root.glob("*/Decks.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    return cands[0] if cands else None


def parse_text(text: str, cards: CardDB) -> list[SavedDeck]:
    """解析 Decks.log 文本。同一套牌在文件里会重复出现多次，按 Deck ID 去重。"""
    out: dict[str, SavedDeck] = {}
    name = ""
    deck_id = ""
    arena = False
    for raw in text.splitlines():
        line = raw.strip()
        # 去掉日志前缀 "I 13:14:06.6737988 "
        line = re.sub(r"^[A-Z]\s+\d{2}:\d{2}:\d{2}\.\d+\s+", "", line)
        if not line:
            continue
        if "Game With Deck:" in line:
            # 竞技场每轮临时一套，不写库，免得污染 data/decks/
            arena = "Starting Arena Game With Deck" in line
            name = deck_id = ""
            continue
        m = _NAME_RE.match(line)
        if m:
            # ^###\s*(?P<name>.+?)$ 不匹配空名；空 ### 行须显式清空，别沿用上一条
            name = m.group("name") if m.group("name").strip() else ""
            deck_id = ""
            continue
        m = _ID_RE.match(line)
        if m:
            deck_id = m.group("id")
            continue
        m = _CODE_RE.match(line)
        if m and deck_id:
            code = m.group("code")
            try:
                parsed = deckcode.decode(code)
            except deckcode.DeckCodeError:
                name = deck_id = ""
                continue
            resolved = deckcode.resolve(parsed, cards, name=name or deck_id)
            if resolved.size < 20:      # 太短的（威兹班之类）不要
                name = deck_id = ""
                continue
            if arena:
                name = deck_id = ""
                continue
            out[deck_id] = SavedDeck(
                deck_id=deck_id,
                name=name or deck_id,
                code=code,
                class_en=resolved.card_class,
                cards=dict(resolved.counts),
            )
            name = deck_id = ""
    return list(out.values())


def load(cards: CardDB, path: Path | None = None) -> list[SavedDeck]:
    p = path or find_decks_log()
    if p is None:
        return []
    try:
        return parse_text(p.read_text(encoding="utf-8", errors="replace"), cards)
    except OSError:
        return []


def best_match(decks: Iterable[SavedDeck], seen: Iterable[str], our_class: str = "",
               cards: CardDB | None = None) -> tuple[SavedDeck | None, float]:
    """在「我保存的卡组」里找出这局用的是哪套。

    依据：职业必须一致，然后看**已经看到的牌**（起手 + 已打出的 + 牌库里露出的）
    落在这套牌里的比例。起手 4 张通常就足以区分同职业的几套牌。
    """
    def norm(cid: str) -> frozenset[str]:
        # 同名不同 id（如 CS2_029 / CORE_CS2_029）是同一张牌；没带卡库就只能硬比
        return frozenset(cards.siblings(cid)) if cards is not None else frozenset((cid,))

    seen_set = {norm(c) for c in seen if c}
    candidates = [d for d in decks if not our_class or d.class_en == our_class]
    if not candidates:
        return None, 0.0
    # 已看到的牌里会混进「生成牌」（幸运币、衍生物、发现出来的牌），
    # 它们本来就不在任何卡组里，直接拉低命中率。先把这些剔掉。
    pool: set[frozenset[str]] = set()
    for d in candidates:
        pool |= {norm(c) for c in d.cards}
    seen_set = {c for c in seen_set if c in pool}
    if not seen_set:
        return None, 0.0

    best: tuple[SavedDeck | None, float] = (None, 0.0)
    for deck in candidates:
        deck_ids = {norm(c) for c in deck.cards}
        hit = sum(1 for cid in seen_set if cid in deck_ids)
        score = hit / len(seen_set)
        if score > best[1]:
            best = (deck, score)
    return best


# 卡组按名字认：同一个名字只留一份文件，手写的 plan 不跟着卡表漂移
def _expand_cards(raw: object) -> dict[str, int]:
    if isinstance(raw, dict):
        return {str(k): int(v) for k, v in raw.items() if isinstance(v, int) and v > 0}
    if isinstance(raw, list):
        return dict(Counter(str(c) for c in raw if isinstance(c, str)))
    return {}


def _normalize_class(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text in CLASS_CN:
        return text
    for en, cn in CLASS_CN.items():
        if text == cn:
            return en
    return text.upper()


def _deck_from_payload(data: dict, fallback_id: str = "", fallback_name: str = "") -> SavedDeck:
    name = str(data.get("name") or fallback_name).strip()
    source = str(data.get("source") or "")
    if not source:
        source = "mine" if fallback_id.startswith("mine_") else "log"
    return SavedDeck(
        deck_id=str(data.get("id") or fallback_id),
        name=name,
        code=str(data.get("code") or ""),
        class_en=_normalize_class(data.get("class")),
        cards=_expand_cards(data.get("cards")),
        summary=str(data.get("summary") or ""),
        plan=data.get("plan") if isinstance(data.get("plan"), dict) else {},
        tags=[str(t) for t in data.get("tags", [])] if isinstance(data.get("tags"), list) else [],
        archetype=str(data.get("archetype") or ""),
        source=source,
    )


def _all_files(decks_dir: Path) -> list[Path]:
    try:
        return sorted(decks_dir.glob("*.json"))
    except OSError:
        return []


def load_dir(decks_dir: Path | None = None) -> list[SavedDeck]:
    """读目录里所有卡组文件；坏文件跳过，别让一张坏牌挡住整个库。"""
    root = Path(decks_dir) if decks_dir is not None else DECKS_DIR
    out: list[SavedDeck] = []
    for path in _all_files(root):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not data.get("cards"):
            continue
        deck = _deck_from_payload(data, path.stem, path.stem)
        if not deck.cards:
            continue
        deck.deck_id = deck.deck_id or path.stem
        deck.name = deck.name or path.stem
        if not deck.source:
            deck.source = "mine" if path.name.startswith("mine_") else "log"
        out.append(deck)
    return out


def load_all(cards: CardDB | None = None, decks_dir: Path | None = None) -> list[SavedDeck]:
    """目录 + 还没迁移的老单文件。同一名字/同一牌表只留一份，手写的优先。"""
    decks = load_dir(decks_dir)
    legacy = Path(OUR_DECK_JSON)
    if legacy.exists():
        try:
            data = json.loads(legacy.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict) and data.get("cards"):
            old = _deck_from_payload(data, "mine_legacy", "")
            old.source = "mine"
            old.name = old.name or "我的卡组"
            decks.append(old)
    # 同名只留一份；没名字或不同名但同职业同牌表也算一套，手写的优先
    by_name: dict[str, SavedDeck] = {}
    for d in decks:
        key = d.name.strip() or "id:" + d.deck_id
        prev = by_name.get(key)
        if prev is None or (d.source == "mine" and prev.source != "mine"):
            by_name[key] = d
    # 同名已经归并过；同职业同牌表但名字不同再按内容去掉（比如改了名的同一套）
    by_cards: dict[tuple[str, tuple], list[SavedDeck]] = {}
    for d in by_name.values():
        key = (d.class_en, tuple(sorted(d.cards.items())))
        by_cards.setdefault(key, []).append(d)
    out = []
    for group in by_cards.values():
        if len(group) == 1:
            out.append(group[0])
            continue
        # 先按名字排一次，让「优先 mine」在多条时也有稳定结果
        group.sort(key=lambda d: (d.source != "mine", d.name))
        out.append(group[0])
    return out


def write_deck(deck: SavedDeck, decks_dir: Path | None = None) -> Path:
    """原子写一套牌；同名文件原地更新（保留 id / 文件名 / 手写字段）。"""
    root = Path(decks_dir) if decks_dir is not None else DECKS_DIR
    root.mkdir(parents=True, exist_ok=True)
    existing = load_dir(root)
    for old in existing:
        if old.name.strip() == deck.name.strip():
            # 文件名/id 不许变：外面记的是旧名字，变了就找不到
            deck = replace(
                deck, deck_id=old.deck_id, source=old.source,
                summary=deck.summary or old.summary,
                plan=deck.plan or old.plan,
                tags=deck.tags or old.tags,
                archetype=deck.archetype or old.archetype,
            )
            path = root / f"{old.deck_id}.json"
            break
    else:
        prefix = "mine_" if deck.source == "mine" else "log_"
        ident = deck.deck_id or prefix + hashlib.md5(deck.name.encode("utf-8")).hexdigest()[:8]
        if not ident.startswith(("mine_", "log_")):
            ident = prefix + ident
        deck = replace(deck, deck_id=ident)
        path = root / (ident if ident.endswith(".json") else ident + ".json")
    payload = deck.to_json()
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return path
        except OSError:
            pass
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def mine_deck(cards_db: CardDB | None, *, name: str, class_en: str,
              counts: dict[str, int], code: str = "", tags: list[str] | None = None) -> Path:
    """手录卡组：同名重复登记只换牌表，不动手写字段。"""
    ident = "mine_" + hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
    root = DECKS_DIR
    summary = plan = old_tags = archetype = None
    for old in load_dir(root):
        if old.name.strip() == name.strip():
            summary, plan = old.summary, old.plan
            old_tags, archetype = old.tags, old.archetype
            break
    deck = SavedDeck(
        deck_id=ident, name=name, code=code, class_en=_normalize_class(class_en),
        cards=dict(counts), summary=summary or "", plan=plan or {},
        tags=list(tags) if tags is not None else (old_tags or []),
        archetype=archetype or "", source="mine",
    )
    return write_deck(deck)


def sync(cards: CardDB | None, decks_dir: Path | None = None) -> int:
    """把 Decks.log 里的卡组落成文件；名字相同就替换，牌表没变就不写。"""
    root = Path(decks_dir) if decks_dir is not None else DECKS_DIR
    migrate_legacy(root)
    before = {d.name.strip(): d for d in load_dir(root)}
    written = 0
    for d in load(cards):
        old = before.get(d.name.strip())
        if old is not None and dict(old.cards) == dict(d.cards) and _normalize_class(
                old.class_en) == _normalize_class(d.class_en):
            continue
        try:
            write_deck(d, root)
            written += 1
        except OSError:
            continue
    return written


def migrate_legacy(decks_dir: Path | None = None) -> Path | None:
    """老 our_deck.json 只迁一次；改名留档，不删用户数据。"""
    old = Path(OUR_DECK_JSON)
    if not old.exists():
        return None
    try:
        data = json.loads(old.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not data.get("cards"):
        return None
    deck = _deck_from_payload(data, "mine_legacy", "")
    deck.source = "mine"
    deck.name = deck.name or "我的卡组"
    path = write_deck(deck, decks_dir)
    backup = old.with_suffix(old.suffix + ".migrated")
    try:
        os.replace(old, backup)
    except OSError:
        pass
    return path


def find_deck(selector: str, decks: Iterable[SavedDeck], decks_dir: Path | None = None):
    """deck show 用：id / 文件名 / 名字都能指到一套牌。"""
    key = str(selector or "").strip()
    if not key:
        return None
    pool = list(decks)
    for d in pool:
        if key == d.deck_id or key == d.name:
            return d
    for d in pool:
        if key in (d.deck_id, Path(d.deck_id).stem, d.name):
            return d
    return None


def load_queued(cards, path: Path | None = None) -> list[SavedDeck]:
    """从 Decks.log 里读「点开始对战」时记录的那套牌。

    客户端会写：Finding Game With Deck: / ### 名字 / # Deck ID / 牌组代码
    竞技场写：Starting Arena Game With Deck: / ### （空名）
    这是**唯一直接告诉你「这局用哪套」的地方**，不用靠看牌去猜。
    """
    path = path or find_decks_log()
    if path is None:
        return []
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return []
    cached = _QUEUED_CACHE.get("key")
    if cached and cached[0] == str(path) and cached[1] == mtime:
        return cached[2]

    out: list[SavedDeck] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for i, line in enumerate(lines):
        if "Finding Game With Deck" not in line and "Starting Arena Game With Deck" not in line:
            continue
        arena = "Starting Arena Game With Deck" in line
        name = deck_id = code = None
        for j in range(i + 1, min(i + 6, len(lines))):
            text = lines[j]
            if "Game With Deck:" in text:   # 下一个条目的头，别读串行
                break
            if "### " in text:
                # 空名要置空，别沿用上一条
                name = text.split("### ", 1)[1].strip()
            elif "# Deck ID" in text:
                m = _QUEUED_ID_RE.search(text)
                deck_id = m.group("id") if m else None
            elif "Deck ID" not in text and text.strip():
                tail = text.split("-", 1)[-1].strip() if " - " in text else text.strip()
                token = tail.split()[-1] if tail.split() else ""
                if token.startswith("AA"):
                    code = token
        if code:
            try:
                resolved = deckcode.resolve(deckcode.decode(code), cards,
                                            name=name or (deck_id or ""))
            except Exception:
                continue
            if resolved is None or resolved.size < 20:
                continue
            out.append(SavedDeck(name=name or f"竞技场·{CLASS_CN.get(resolved.card_class, resolved.card_class)}",
                                 deck_id=deck_id or "", code=code,
                                 cards=dict(resolved.counts),
                                 class_en=resolved.card_class or "",
                                 queued_at=ts_seconds(line) or 0.0))
    _QUEUED_CACHE["key"] = (str(path), mtime, out)
    return out


def pick_queued(queued: Iterable[SavedDeck], game_ts: str) -> SavedDeck | None:
    """从已排队的卡组里挑出本局开始前最近的一套；拿不到时间就退回最后一条。"""
    items = list(queued)
    if not items:
        return None
    game_secs = ts_seconds(game_ts)
    if game_secs is None or all((d.queued_at or 0.0) <= 0 for d in items):
        return items[-1]
    eligible = [d for d in items
                if (d.queued_at or 0.0) > 0 and d.queued_at <= game_secs + 5]
    return eligible[-1] if eligible else items[-1]


_QUEUED_CACHE: dict[str, object] = {}
