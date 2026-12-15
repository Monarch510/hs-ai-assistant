"""命令行：原型库：列表 / 导入 / 盒子同步。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from datetime import datetime, timedelta

from . import meta_box
from .cli_boot import _db
from .meta import MetaDB, import_archetypes, pick_key_cards
from .paths import META_DIR


def cmd_meta(args: argparse.Namespace) -> int:
    db = _db()
    if args.action == "list":
        meta = MetaDB.load(db)
        for a in meta:
            # 按「关键牌」顺序显示，不是按费用/插入顺序 —— 名字就是用第一张取的，
            # 列表里却显示四张便宜牌的话，名字和依据对不上，没法核对。
            keys = pick_key_cards(a.cards, db, limit=4)
            top = "、".join(db.display_name(c) for c in keys)
            print(f"{a.id:<20} {a.name:<16} {a.class_cn:<5} 先验 {a.prior:.2f}  关键牌：{top}")
        print(f"共 {len(meta)} 个原型（{META_DIR}）")
        return 0
    if args.action == "import":
        if not args.file or not Path(args.file).is_file():
            print("用法：python -m hsai meta import --file <卡组表.json>")
            return 2
        try:
            payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"读取卡组表失败：{exc}")
            return 2
        if not isinstance(payload, dict) or not isinstance(payload.get("archetypes"), list):
            print("卡组表格式不对：需要含 archetypes 列表的 JSON 对象")
            return 2
        for a in payload["archetypes"]:
            if not isinstance(a, dict):
                print("卡组表格式不对：每个原型要是 JSON 对象")
                return 2
            cards = a.get("cards")
            if cards is not None and not isinstance(cards, dict):
                print("卡组表格式不对：cards 要是 JSON 对象")
                return 2
            try:
                float(a.get("share", 1.0))
            except (TypeError, ValueError):
                print("卡组表格式不对：share 要是数字")
                return 2
        meta = MetaDB.load(db)
        meta = import_archetypes(payload, db, meta)
        if not getattr(args, "dry_run", False):
            meta.save()
        print(f"已导入，共 {len(meta)} 个原型 -> {META_DIR}")
        return 0
    if args.action == "sync-box":
        return _sync_box(db, args)
    return 2


def _print_box_report(report: dict, *, keep: bool = False, dry_run: bool = False) -> None:
    fetch = report.get("fetch") or {}
    print(f"读取 {fetch.get('bytes', 0) // 1024 // 1024} MB / "
          f"{fetch.get('entries', 0)} 套（{fetch.get('chunks', 0)} 块），"
          f"时间跨度 {fetch.get('oldest', '?')} ~ {fetch.get('newest', '?')}")
    print(f"模式过滤：剔除非标准 {report.get('skipped_mode', 0)} 套；"
          f"时间窗口外 {report.get('skipped_time', 0)} 套；"
          f"无职业 {report.get('skipped_class', 0)} 套；"
          f"卡数非 30/40 {report.get('skipped_size', 0)} 套；"
          f"不足 {report.get('min_decks', 5)} 套的流派 {report.get('skipped_small', 0)} 套")
    for cls, info in (report.get("classes") or {}).items():
        print(f"{cls}：{info['total']} 套，top {len(info['top'])}")
        for row in info["top"]:
            print(f"  {row['name']:<16} {row['decks']:>4} 套  占比 {row['prior']:.0%}")
    unknown = report.get("unknown") or {}
    print(f"未知卡 {report.get('unknown_total', 0)} 次"
          f"（{len(unknown)} 种，本地卡库没有，已跳过但不丢整套）")
    print(f"{'将写入' if dry_run else '写入'} {report.get('kept', 0)} 个原型 -> {META_DIR}")
    if dry_run:
        print("--dry-run：以上只是演练，未落盘")
    elif report.get("backup"):
        print(f"旧库已备份到 {report['backup']}（原 data/meta 已清空，只留新文件）")
    elif keep:
        print("--keep：旧库未删除，新文件已追加")


def _sync_box(db, args) -> int:
    days = max(getattr(args, "days", 7) or 7, 1)
    cutoff = datetime.now() - timedelta(days=days)
    dry_run = bool(getattr(args, "dry_run", False))
    try:
        report, _ = meta_box.sync(
            cutoff, db, days=days, per_class=getattr(args, "per_class", 5),
            mode=getattr(args, "mode", "标准") or "标准",
            min_decks=getattr(args, "min_decks", 5), keep=getattr(args, "keep", False),
            write=not dry_run,
        )
    except (OSError, ValueError, UnicodeError) as exc:
        print(f"同步失败，保留原库：{type(exc).__name__}: {exc}")
        return 2
    report["min_decks"] = getattr(args, "min_decks", 5)
    _print_box_report(report, keep=getattr(args, "keep", False), dry_run=dry_run)
    return 0
