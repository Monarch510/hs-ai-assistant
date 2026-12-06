# -*- coding: utf-8 -*-
"""最终审计：新 pattern 命中面 + 占位符替换对全库的影响。"""
import json
import re
import sys

sys.path.insert(0, ".")
from hsai import cards, model

db = cards.load()

NEW = {
    "晶化魔网": r"随机召唤一个法力值消耗为（(\d+)）的随从。(\d+)随机",
    "迸发魔网": r"随机对一个敌方随从造成(\d+)点伤害，超过目标生命值的伤害会命中敌方英雄",
    "撕裂现实": r"随机将(\d+)张来自过去的法师法术牌置入你的手牌",
}

def clean(t):
    t = re.sub(r"<[^>]+>", "", t or "").replace("$", "").replace("#", "")
    return re.sub(r"\{\d+\}", "4", t)

print("=== 最终新 pattern 命中面 ===")
for name, rx in NEW.items():
    r = re.compile(rx)
    hits = [(c.id, c.name) for c in db.by_id.values() if r.search(clean(c.text))]
    print(f"{name}: {len(hits)} -> {hits}")

# 占位符替换后，全库 parse_effect 与旧行为的差异：只看【现在能被旧内置正则命中、且数值含4】的牌
print()
print("=== 占位符替换后仍改变内置解析的牌（raw_text 含 {0} 且内置 dmg/buff/summon 守门已跳过的除外）===")
from hsai.model_effects import Effect, _pattern_effect
changed = []
for c in db.by_id.values():
    raw = c.text or ""
    if "{0}" not in raw:
        continue
    # 看表驱动/内置是否有 4 这个默认值混进了非占位字段
    e = model.parse_effect(c)
    # 只报告：本来 known=False 或字段为0，现在因为4变成有值的（且不是新 pattern 命中的）
    sus = []
    if e.damage == 4: sus.append("dmg4")
    if e.buff_atk == 4 or e.buff_hp == 4: sus.append("buff4")
    if e.summon_atk == 4 or e.summon_hp == 4: sus.append("summon4")
    if e.draw == 4: sus.append("draw4")
    if sus:
        changed.append((c.id, c.name, sus, e.note))
for row in changed[:30]:
    print(f"  {row[0]} {row[1]}: {row[2]} note={row[3]!r}")
print(f"  共 {len(changed)} 张含占位符且带4的牌（多数是表驱动给的真值，正常）")

known = sum(1 for c in db.by_id.values() if model.parse_effect(c).known)
print(f"\nknown 总数: {known}（基线门槛 14981）")
