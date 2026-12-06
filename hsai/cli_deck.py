"""命令行：卡组：导入对手卡组库 / 设置自己的卡组。"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from . import decks as decks_mod
from .cards import CardDB
from .cli_boot import _db
from .meta import Archetype, MetaDB
from .paths import DECKS_DIR


def _deck_from_code(db: CardDB, code: str, name: str = ""):
    """解码卡组代码；出错时给出人话解释。"""
    from . import deckcode

    try:
        parsed = deckcode.decode(code)
    except deckcode.DeckCodeError as exc:
        print(f"卡组代码解析失败：{exc}")
        print("请确认复制的是客户端「复制卡组」出来的那串（一般以 AAEC 开头）。")
        return None
    resolved = deckcode.resolve(parsed, db, name=name)
    if resolved.unknown:
        print(f"有 {len(resolved.unknown)} 张牌在卡牌库里查不到（dbfId: {resolved.unknown[:6]}）")
        print("通常是版本太新，先跑一次 python -m hsai cards --update")
    return resolved

def cmd_deck(args: argparse.Namespace) -> int:
    db = _db()
    action = args.action

    if action == "show":
        saved = decks_mod.load_all(db)
        # show 的位置参数复用 code 槽位，--name 也能当选择器
        selector = getattr(args, "code", "") or getattr(args, "name", "") or ""
        target = decks_mod.find_deck(selector, saved, DECKS_DIR)
        if target is None and len(saved) == 1:
            target = saved[0]
        if target is None:
            if saved:
                print("多套卡组，请带 id / 文件名 / 名字选一套：")
                for d in saved:
                    print(f"  {d.class_cn:5s} {d.name}  (id {d.deck_id})")
            else:
                print("尚未设置自己的卡组（python -m hsai deck mine <卡组代码>）")
            return 2
        path = DECKS_DIR / f"{target.deck_id}.json"
        try:
            print(path.read_text(encoding="utf-8"))
        except OSError:
            # legacy 卡组还没落盘：按同一套牌的字段现拼一份，别让用户看到空
            print(json.dumps(target.to_json(), ensure_ascii=False, indent=1))
        return 0

    if action == "list":
        decks_mod.sync(db)
        saved = sorted(decks_mod.load_all(db), key=lambda d: d.name)
        if not saved:
            print("没读到卡组。确认游戏写过日志（Decks.log）。")
            return 2
        print(f"共有 {len(saved)} 套卡组：")
        for d in saved:
            print(f"  {d.class_cn:5s} {d.size:2d}张  {d.name}  (id {d.deck_id}, {d.source})")
        return 0

    if action in ("add", "import"):
        if not args.code:
            print("用法：python -m hsai deck add <卡组代码>")
            return 2
        resolved = _deck_from_code(db, args.code, args.name or "")
        if resolved is None:
            return 2
        print(f"解出卡组：{resolved.name}｜{resolved.card_class}｜{resolved.size} 张｜{resolved.format_cn}")
        for c in resolved.cards:
            print(f"  {c.cost}  {c.name} ×{resolved.counts[c.id]}")
        if resolved.size < 15:
            print(f"\n[注意] 只有 {resolved.size} 张，解出来明显不完整，先不写入库。")
            return 2
        if resolved.size < 25:
            print(f"\n[提示] 只有 {resolved.size} 张（不是满编 30），按标志牌入库，预判仍可用。")

        meta = MetaDB.load(db)
        # 用 md5 而不是内置 hash()：Python 的字符串 hash 每个进程都不一样，
        # 导致同一套牌重复导入会生成新 id、库里出现重复项。
        import hashlib

        arch_id = "deck_" + hashlib.md5(args.code.encode("utf-8")).hexdigest()[:8]
        # 新导入的牌不要压过同职业已有原型：先验取该职业现有原型的平均值
        same = [b for b in meta if b.card_class == resolved.card_class]
        prior = sum(b.prior for b in same) / len(same) if same else 1.0
        meta.upsert(
            Archetype(
                id=arch_id,
                name=args.name or resolved.name,
                card_class=resolved.card_class,
                prior=prior,
                cards=dict(resolved.counts),
                tags=["导入"],
                source="deckcode",
                unexpected=0.02 if resolved.size < 25 else 1e-4,
            )
        )
        meta.save()
        print(f"\n已加入对手卡组库（{len(meta)} 个原型）。之后遇到同样职业会用它来预判。")
        return 0

    if action == "mine":
        if args.file:
            try:
                payload = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as exc:
                print(f"读卡组文件失败：{exc}")
                return 2
            if not isinstance(payload, dict) or not isinstance(payload.get("cards"), list):
                print("卡组文件格式不对：需要含 cards 列表的 JSON 对象")
                return 2
            resolved, missing = [], []
            for key in payload["cards"]:
                if not isinstance(key, str):
                    continue
                c = db.by_name_or_id(key)
                if c is None:
                    missing.append(str(key))
                else:
                    resolved.append(c.id)
            if not resolved:
                print("没解析出任何牌，未改动卡组")
                return 2
            name = str(payload.get("name") or "我的卡组")
            path = decks_mod.mine_deck(
                db, name=name,
                class_en=str(payload.get("class") or "").upper(),
                tags=payload.get("tags") or [],
                counts=dict(Counter(resolved)),
            )
            print(f"已保存 {len(resolved)} 张牌 -> {path}")
            if missing:
                print("以下名字没在卡牌库里找到：" + "、".join(missing))
            return 0
        if not args.code:
            print("用法：python -m hsai deck mine <卡组代码>")
            return 2
        resolved = _deck_from_code(db, args.code, args.name or "")
        if resolved is None:
            return 2
        name = args.name or resolved.name
        counts = dict(resolved.counts)
        path = decks_mod.mine_deck(
            db, name=name, class_en=resolved.card_class,
            counts=counts, code=args.code,
        )
        print(f"已保存我方卡组：{name}（{sum(counts.values())} 张）-> {path}")
        return 0
