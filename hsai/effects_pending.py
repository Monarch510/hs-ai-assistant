"""引擎认不出的牌：局末攒成清单，等人（或 DSH 里的 AI）补规则。

为什么只记录不自动补
--------------------
解析规则一改，就查不到「哪一局哪张牌因为哪条改动」开始算错；斩杀估算也会
静默变化。所以这里只往 `data/effects_pending.jsonl` 追加一行，真正的规则
由人看过之后手动加进 `data/effects.json`（`effects_ai.validate_rule` 是验证器，
运行时不出手）。
"""

from __future__ import annotations

from datetime import datetime
import json
import os
import re
from pathlib import Path
from typing import Any

from .cards import CLASS_CN, Card, CardDB
from .paths import EFFECTS_PENDING_JSONL

PENDING_PATH = EFFECTS_PENDING_JSONL


def load_pending(path: Path | str | None = None, prune: bool = False,
                 cards_db: "CardDB | None" = None) -> list[dict[str, Any]]:
    """读待补清单；缺文件/坏行都按空处理。

    默认值在调用时才取 PENDING_PATH：测试会把模块常量改道到临时目录，
    写成 `path=PENDING_PATH` 会拿到 import 时的旧值。

    prune=True 时把已经能被 parse_effect 识别的条目从清单里删掉（写回文件），
    避免 UI/DSH 反复把同一批已修好的牌发回来。
    """
    target = Path(path or PENDING_PATH)
    if not target.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8", errors="replace").split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("name"):
            rows.append(row)
    if not prune or not rows:
        return rows
    # 卡牌库只加载一次：一行一载会让 21 行的清单拖出 20+ 次 IO
    db = cards_db
    if db is None:
        try:
            from . import cards as cards_mod
            db = cards_mod.load()
        except Exception:
            db = None
    if db is not None:
        # 早期写进清单的行可能是乱码（UTF-8 被按 GBK 解过），
        # 有 id 就按卡库里的真名/真文本覆盖，否则永远判不出 known
        for row in rows:
            cid = str(row.get("id") or "")
            card = db.get(cid) if cid else None
            if card is None:
                card = db.by_name_or_id(str(row.get("name") or ""))
            if card is not None:
                row.update(name=card.name, cost=card.cost, type=card.type,
                           card_class=card.card_class, text=card.text or "")
    kept = [r for r in rows if not _row_is_known(r, db)]
    if len(kept) == len(rows):
        return rows
    # 写回精简后的清单；写失败宁可留着重复项也不丢数据
    try:
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
            encoding="utf-8",
        )
        os.replace(tmp, target)
    except OSError:
        return rows
    return kept


def _row_is_known(row: dict[str, Any], cards_db: CardDB | None) -> bool:
    """这一行的牌现在 parse_effect 能识别了吗？

    卡牌库里查不到的（事件卡 / token 卡）直接用行里存的 text 构造 Card 来判，
    不能因为 db.get 拿不到就把已修好的牌留在清单里。
    """
    from . import model

    cid = str(row.get("id") or "")
    card = cards_db.get(cid) if (cards_db is not None and cid) else None
    if card is None and cards_db is not None:
        # 卡牌进库前写的行 id/text 都空、name 退化成原始 id；库更新后按名字再查，
        # 否则这些行永远删不掉（BE_EVENT_106 就是这样卡住的）。
        card = cards_db.by_name_or_id(str(row.get("name") or ""))
    if card is not None and card.type in ("ENCHANTMENT", "HERO", "HERO_POWER"):
        # 附魔/英雄实体不是「打出的牌」，早期卡库缺条目时漏进来，清掉
        return True
    if card is None:
        text = str(row.get("text") or "")
        if not text:
            # 查无此牌且没存 text：既可能是真·未录入，也可能是 token/事件卡 db 没下。
            # 没法判 known，必须留着，不能静默删（用户看不见了，问题就埋住了）。
            return False
        card = Card(
            id=cid or "?",
            name=str(row.get("name") or "?"),
            cost=int(row.get("cost") or 0),
            type=str(row.get("type") or "SPELL"),
            card_class=str(row.get("card_class") or "NEUTRAL"),
            text=text,
        )
    try:
        eff = model.parse_effect(card)
    except Exception:
        return False
    if not eff.known:
        return False
    return True


def append_pending(names: list[str], cards: CardDB | None,
                   path: Path | str | None = None) -> list[str]:
    """把这一局认不出的牌补进清单，返回这次新加的牌名（已记过的跳过）。

    只追加没见过的新牌：同一张牌每局重复出现会把文件撑成几千行，
    反而没人看得下去。
    """
    target = Path(path or PENDING_PATH)
    fresh = _new_names(names, load_pending(target))
    if not fresh:
        return []
    ts = datetime.now().isoformat(timespec="seconds")
    lines = []
    for name in fresh:
        card: Card | None = cards.by_name_or_id(name) if cards is not None else None
        lines.append(json.dumps({
            "name": name,
            "id": card.id if card is not None else "",
            "cost": card.cost if card is not None else None,
            "type": card.type if card is not None else "",
            "card_class": card.card_class if card is not None else "",
            "text": (card.text or "") if card is not None else "",
            "first_seen": ts,
        }, ensure_ascii=False))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError:
        return []
    return fresh


def _new_names(names: list[str], rows: list[dict[str, Any]]) -> list[str]:
    seen = {str(r.get("name") or "") for r in rows}
    out: list[str] = []
    for name in names:
        name = str(name or "").strip()
        if name and name not in seen and name not in out:
            out.append(name)
    return out


def build_prompt(rows: list[dict[str, Any]], cards_db: "CardDB | None" = None) -> str:
    """待补牌素材：一行一张（id ｜ 名字 ｜ 费用 ｜ 类型 ｜ 职业），下一行卡面。"""
    if not rows:
        return "引擎没有待补的卡牌效果。"
    out: list[str] = []
    for row in rows:
        key = str(row.get("id") or row.get("name") or "")
        card = cards_db.by_name_or_id(key) if cards_db is not None and key else None
        name = (card.name if card is not None else None) or row.get("name") or "?"
        cid = (card.id if card is not None else None) or row.get("id") or "无 id"
        cost = row.get("cost")
        if cost is None and card is not None:
            cost = card.cost
        ctype = row.get("type") or (card.type if card is not None else "") or "?"
        cls = row.get("card_class") or (card.card_class if card is not None else "") or ""
        head = f"- {cid} ｜ {name} ｜ {cost if cost is not None else '?'} 费 ｜ {ctype}"
        if cls and cls != "NEUTRAL":
            head += f"（{CLASS_CN.get(cls, cls)}）"
        text = str(row.get("text") or (card.text if card is not None else "") or "").strip()
        text = re.sub(r"<[^>]+>", "", text).strip()
        out.append(head)
        out.append("  卡面：" + (text or "（卡面缺失）"))
    return "\n".join(out)
