# -*- coding: utf-8 -*-
"""临时探针：验证候选正则在真实卡面（与同类牌）上的命中情况。"""
import json
import re
import sys

sys.path.insert(0, ".")

TEXTS = {
    "MEND_502": "随机召唤一个法力值消耗为（{0}）的随从。6随机召唤一个法力值消耗为（{0}）的随从，触发{1}次。",
    "MEND_500": "随机对一个敌方随从造成${0}点伤害，超过目标生命值的伤害会命中敌方英雄。4随机对一个敌方随从造成${0}点伤害，触发{1}次。超过目标生命值的伤害会命中敌方英雄。",
    "CATA_EVENT_110t4": "复原八个法力水晶。施放所有接邻的守护巨龙的精华。",
    "AV_218": "使所有随从变形成为1/1的绵羊。",
    "GVG_001": "随机对一个敌方随从造成\n$4点伤害。",
    "CATA_EVENT_110t6": "召唤一条8/8的龙。施放所有接邻的守护巨龙的精华。",
    "DINO_428": "将一个随从的属性值变为8/10并使其获得吸血。随机迫使一个敌方随从攻击该随从。",
    "WW_092": "检视你的牌库底的三张牌，抽其中一张，摧毁其余牌。",
    "BT_002": "使你牌库中所有法术牌的法力值消耗减少（1）点。",
    "NX2_001": "随机将2张来自过去的法师法术牌置入你的手牌，其法力值消耗减少（2）点。",
    "BRMA14_11": "填满所有空的法力水晶。",
}

PATTERNS = {
    "mend_summon": r"随机召唤一个法力值消耗为（\{0\}）的随从",
    "mend_damage": r"随机对一个敌方随从造成\$\{0\}点伤害",
    "restore_crystal": r"复原([一二两三四五六七八九十])个法力水晶",
    "mass_polymorph": r"使所有随从变形成为(\d+)/(\d+)的",
    "flamecannon": r"随机对一个敌方随从造成\s*(\d+)点伤害",
    "summon_dragon": r"召唤一条(\d+)/(\d+)的龙",
    "set_stats": r"将一个随从的属性值变为(\d+)/(\d+)",
    "deckbottom_draw": r"牌库底的([一二两三四五])张牌，抽其中一张",
    "deck_costdown": r"使你牌库中所有法术牌的法力值消耗减少（(\d+)）点",
    "rip_reality": r"随机将(\d+)张来自过去的法师法术牌置入你的手牌，其法力值消耗减少（(\d+)）点",
    "fill_crystals": r"填满所有空的法力水晶",
}

for name, rx in PATTERNS.items():
    print(f"== {name}: {rx}")
    for cid, text in TEXTS.items():
        m = re.search(rx, text)
        if m:
            print(f"   HIT {cid}: groups={m.groups()}")
print()

# 在整张卡牌数据库上跑，检查误伤
from hsai import cards

db = cards.load()
for name, rx in PATTERNS.items():
    r = re.compile(rx)
    hits = []
    for c in db.by_id.values():
        text = re.sub(r"<[^>]+>", "", c.text or "").replace("$", "").replace("#", "")
        if r.search(text):
            hits.append((c.id, c.name))
    print(f"{name}: {len(hits)} hits -> {hits[:12]}")
