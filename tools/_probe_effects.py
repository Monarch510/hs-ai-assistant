# -*- coding: utf-8 -*-
"""临时探针：看 17 张未建模牌当前 parse_effect 的结果。改完规则后核对。"""
import sys

sys.path.insert(0, ".")
from hsai.cards import Card
from hsai.model_effects import parse_effect

CASES = [
    ("MEND_502", "SPELL", 5, "随机召唤一个法力值消耗为（{0}）的随从。6随机召唤一个法力值消耗为（{0}）的随从，触发{1}次。"),
    ("TIME_000ta", "SPELL", 0, "什么都不做。<i>这条时间线很完美！</i>"),
    ("CATA_EVENT_110t4", "SPELL", 6, "复原八个法力水晶。施放所有接邻的守护巨龙的精华。"),
    ("AV_661e2", "ENCHANTMENT", 0, "{0}使其获得+1攻击力。"),
    ("MEND_500", "SPELL", 4, "随机对一个敌方随从造成${0}点伤害，超过目标生命值的伤害会命中敌方英雄。4随机对一个敌方随从造成${0}点伤害，触发{1}次。超过目标生命值的伤害会命中敌方英雄。"),
    ("TIME_000tb", "SPELL", 0, "<b>回溯</b>这张牌的效果。"),
    ("EDR_100t9", "SPELL", 0, "<b>复生</b>。<b>复生</b>时会具有所有生命值和附加效果。"),
    ("AV_218", "SPELL", 7, "使所有随从变形成为1/1的绵羊。"),
    ("GVG_001", "SPELL", 2, "随机对一个敌方随从造成\n$4点伤害。"),
    ("CATA_EVENT_110t6", "SPELL", 6, "召唤一条8/8的龙。施放所有接邻的守护巨龙的精华。"),
    ("DINO_428", "SPELL", 7, "将一个随从的属性值变为8/10并使其获得<b>吸血</b>。随机迫使一个敌方随从攻击该随从。"),
    ("WW_092", "SPELL", 1, "检视你的牌库底的三张牌，抽其中一张，摧毁其余牌。"),
    ("SCH_235", "SPELL", 1, "随机向敌方随从发射三枚飞弹，使其变形成为法力值消耗减少（1）点的随从。"),
    ("BE_250", "SPELL", 2, "将你牌库中的所有法术牌移至牌库顶。每回合你可以选择从牌库顶或牌库底抽牌。"),
    ("BT_002", "SPELL", 4, "使你牌库中所有法术牌的法力值消耗减少（1）点。"),
    ("NX2_001", "SPELL", 4, "随机将2张来自过去的法师法术牌置入你的手牌，其法力值消耗减少（2）点。"),
    ("BRMA14_11", "SPELL", 0, "填满所有空的法力水晶。"),
]

for cid, ctype, cost, text in CASES:
    c = Card(id=cid, name=cid, type=ctype, cost=cost, text=text)
    e = parse_effect(c)
    print(
        f"{cid}: known={e.known} dmg={e.damage} scope={e.scope} aoe={e.aoe} draw={e.draw} "
        f"mana={e.mana} buff=({e.buff_atk},{e.buff_hp}) summon=({e.summon_atk},{e.summon_hp}x{e.summon_count}) "
        f"destroy={e.destroy} set_hp={e.set_hp} discover={e.discover} cost_self={e.cost_delta_self} "
        f"minion_only={e.minion_only} freeze={e.freeze} note={e.note!r}"
    )
