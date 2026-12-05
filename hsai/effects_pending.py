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
from pathlib import Path
from typing import Any

from .cards import Card, CardDB
from .paths import EFFECTS_PENDING_JSONL

PENDING_PATH = EFFECTS_PENDING_JSONL


def load_pending(path: Path | str | None = None) -> list[dict[str, Any]]:
    """读待补清单；缺文件/坏行都按空处理。

    默认值在调用时才取 PENDING_PATH：测试会把模块常量改道到临时目录，
    写成 `path=PENDING_PATH` 会拿到 import 时的旧值。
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
    return rows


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


def build_prompt(rows: list[dict[str, Any]]) -> str:
    """拼一段可以直接粘给 AI 的说明 + 待补清单。"""
    if not rows:
        return "引擎没有待补的卡牌效果。"
    head = [
        "这个仓库是炉石传说本地副驾（Python 标准库）。下面这些牌的效果引擎解析不出来，",
        "请在 data/effects.json 的 patterns 里补正则规则，或改 hsai/model_effects.py 的 parse_effect。",
        "补完请跑 python -m unittest discover -s tests，并为新规则加一条用例。",
        "",
    ]
    body = []
    for row in rows:
        body.append(f"- {row.get('name')}（{row.get('id') or '无 id'}，"
                    f"{row.get('cost') if row.get('cost') is not None else '?'} 费，"
                    f"{row.get('type') or '?'}）")
        body.append(f"  卡面：{row.get('text') or '（卡面缺失）'}")
    return "\n".join(head + body)
