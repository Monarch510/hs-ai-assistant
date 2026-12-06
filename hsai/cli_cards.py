"""命令行：卡牌库查看与更新。"""

from __future__ import annotations

import argparse

from . import cards as cards_mod
from . import effects_pending


def cmd_cards(args: argparse.Namespace) -> int:
    if getattr(args, "pending", False):
        return _show_pending()
    if args.update or not cards_mod.cache_path().exists():
        db = cards_mod.update()
    else:
        db = cards_mod.load()
    print(f"卡牌库：{len(db)} 张，缓存于 {cards_mod.cache_path()}")
    if args.search:
        for c in list(db.by_id.values()):
            if args.search in c.name or args.search.upper() == c.id:
                print(f"  {c.id:<18} {c.name:<12} {c.cost}费 {c.class_cn}{c.type_cn} {c.atk}/{c.health} {c.keyword_cn}")
    return 0


def _show_pending() -> int:
    """列出认不出的牌。空白 = 引擎认得现在的卡，什么都不用做。"""
    rows = effects_pending.load_pending(prune=True)
    if not rows:
        print("没有待补的卡牌效果。")
        return 0
    print(f"待补 {len(rows)} 张：{effects_pending.PENDING_PATH}")
    for row in rows:
        cost = row.get("cost")
        print(f"  {row.get('name', '?'):<12} {row.get('id') or '-':<16} "
              f"{cost if cost is not None else '?'}费 {row.get('type') or '?'}")
        text = str(row.get("text") or "").strip()
        if text:
            print(f"    卡面：{text}")
    return 0
