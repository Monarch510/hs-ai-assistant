# -*- coding: utf-8 -*-
"""对比：占位符 {N} 替换前后，每张牌的内置正则解析字段变化。"""
import json
import re
import sys

sys.path.insert(0, ".")
from hsai import cards
from hsai.model_effects import Effect

db = cards.load()

_CN = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5}

def parse_with(clean_fn):
    results = {}
    DMG = re.compile(r"造成\s*(\d+)点伤害")
    BUFF = re.compile(r"获得\+(\d+)/\+(\d+)")
    SUMMON = re.compile(r"召唤(?:一个)?(\d+)/(\d+)")
    DRAW = re.compile(r"抽(一张|两张|三张|四张|\d+张)牌")
    for c in db.by_id.values():
        text = re.sub(r"<[^>]+>", "", c.text or "").replace("$", "").replace("#", "")
        text = clean_fn(text)
        eff = Effect()
        if mm := DMG.search(text):
            eff.damage = int(mm.group(1))
        if mm := BUFF.search(text):
            eff.buff_atk, eff.buff_hp = int(mm.group(1)), int(mm.group(2))
        if mm := SUMMON.search(text):
            eff.summon_atk, eff.summon_hp = int(mm.group(1)), int(mm.group(2))
        if mm := DRAW.search(text):
            tok = mm.group(1).rstrip("张")
            eff.draw = int(tok) if tok.isdigit() else _CN.get(tok, 1)
        results[c.id] = eff
    return results

before = parse_with(lambda t: t)
after = parse_with(lambda t: re.sub(r"\{\d+\}", "4", t))

changed = []
for cid in before:
    b, a = before[cid], after[cid]
    key_b = (b.damage, b.buff_atk, b.buff_hp, b.summon_atk, b.summon_hp, b.draw)
    key_a = (a.damage, a.buff_atk, a.buff_hp, a.summon_atk, a.summon_hp, a.draw)
    if key_b != key_a:
        card = db.by_id.get(cid)
        if card is None:
            continue
        changed.append((cid, card.name, (card.text or "")[:70].replace("\n", " "), key_b, key_a))

print(f"占位符替换改变了 {len(changed)} 张牌的内置正则解析：")
for cid, name, txt, kb, ka in changed:
    print(f"  {cid} {name}: dmg/buff/summon/draw {kb} -> {ka}")
    print(f"     卡面: {txt}")
