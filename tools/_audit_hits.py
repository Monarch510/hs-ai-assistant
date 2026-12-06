# -*- coding: utf-8 -*-
"""审计：新规则/新内置正则会不会误伤其它牌、有没有让 known 回退。"""
import json
import re
import sys

sys.path.insert(0, ".")
from hsai import cards, model

db = cards.load()

NEW_PATTERNS = [
    ("撕裂现实", r"随机将(\d+)张来自过去的法师法术牌置入你的手牌"),
    ("晶化魔网", r"随机召唤一个法力值消耗为（(\d+|\{\d+\})）的随从"),
    ("迸发魔网", r"随机对一个敌方随从造成(\d+)点伤害，超过目标生命值的伤害会命中敌方英雄"),
    ("青铜守护巨龙", r"复原([一二两三四五六七八九十])个法力水晶"),
    ("绿色守护巨龙", r"召唤一条(\d+)/(\d+)的龙"),
    ("液力压裂", r"牌库底的([一二两三四五])张牌，抽其中一张"),
    ("衰变飞弹", r"使其变形成为法力值消耗减少（(\d+)）点的随从"),
    ("诺甘农的圆盘", r"将你牌库中的所有法术牌移至牌库顶"),
    ("维持时间线", r"什么都不做"),
    ("回溯时间线", r"回溯.*这张牌的效果"),
    ("回荡恐怖", r"复生时会具有所有生命值和附加效果"),
]

def clean(t):
    t = re.sub(r"<[^>]+>", "", t or "").replace("$", "").replace("#", "")
    return re.sub(r"\{\d+\}", "4", t)

print("=== 新 patterns 全库命中面 ===")
for name, rx in NEW_PATTERNS:
    r = re.compile(rx)
    hits = [(c.id, c.name) for c in db.by_id.values() if r.search(clean(c.text))]
    print(f"{name}: {len(hits)} -> {hits[:8]}")

print()
print("=== 新内置正则命中面（parse 后字段非默认的牌）===")
checks = {
    "复原N水晶→mana": lambda e: e.mana >= 2,
    "填满空水晶→mana10": lambda e: e.mana == 10,
    "属性值变为N/M→buff": lambda e: "属性值变为固定身材" in (e.note or ""),
    "群体变形→destroy": lambda e: "群体变形" in (e.note or ""),
    "牌库法术减费→cost_delta_self": lambda e: e.cost_delta_self < 0,
    "占位符替换→含{0}牌": None,
}
for label, pred in checks.items():
    if pred is None:
        continue
    hits = [(c.id, c.name) for c in db.by_id.values() if pred(model.parse_effect(c))]
    print(f"{label}: {len(hits)} -> {hits[:15]}")

print()
print("=== 含 {N} 占位符的牌（被替换成4）===")
ph = [(c.id, c.name) for c in db.by_id.values() if re.search(r"\{\d+\}", c.text or "")]
print(f"{len(ph)} -> {ph[:20]}")

known = sum(1 for c in db.by_id.values() if model.parse_effect(c).known)
print()
print(f"known 总数: {known}（基线门槛 14981）")
