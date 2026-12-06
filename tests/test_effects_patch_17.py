"""本批 17 张未建模牌的解析规则。

11 张走 data/effects.json 表驱动，5 张走 hsai/model_effects.py 内置文本规则，
1 张（强化 AV_661e2）原本就已识别、只作回归。

钉行为：
- 每张牌 parse_effect 后 known=True，关键字段语义符合预期；
- 反向用例：不该命中的文本匹配不到新 pattern（regex 没写太宽）；
- 占位符 {0} 不该让内置正则把默认值 4 当成真实数值（通识强袭/复苏之泉等抉择牌）。
"""

from __future__ import annotations

import json
import re
import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.paths import EFFECTS_JSON

# (id, 名称, 费用, 卡面文本, 期望字段子集)
CASES = [
    ("MEND_502", "晶化魔网", 5,
     "随机召唤一个法力值消耗为（{0}）的随从。6随机召唤一个法力值消耗为（{0}）的随从，触发{1}次。",
     {"summon_n": 1, "summon_cost": 4, "summon_count": 1}),
    ("TIME_000ta", "维持时间线", 0,
     "什么都不做。<i>这条时间线很完美！</i>",
     {"known": True}),
    ("CATA_EVENT_110t4", "青铜守护巨龙的精华", 6,
     "复原八个法力水晶。施放所有接邻的守护巨龙的精华。",
     {"mana": 8}),
    ("AV_661e2", "强化", 0,
     "{0}使其获得+1攻击力。",
     {"buff_atk": 1}),
    ("MEND_500", "迸发魔网", 4,
     "随机对一个敌方随从造成${0}点伤害，超过目标生命值的伤害会命中敌方英雄。4随机对一个敌方随从造成${0}点伤害，触发{1}次。超过目标生命值的伤害会命中敌方英雄。",
     {"damage": 4, "minion_only": True}),
    ("TIME_000tb", "回溯时间线", 0,
     "<b>回溯</b>这张牌的效果。",
     {"known": True}),
    ("EDR_100t9", "回荡恐怖", 0,
     "<b>复生</b>。<b>复生</b>时会具有所有生命值和附加效果。",
     {"known": True}),
    ("AV_218", "群体变形", 7,
     "使所有随从变形成为1/1的绵羊。",
     {"destroy": True, "scope": "all_minions", "aoe": True}),
    ("GVG_001", "烈焰轰击", 2,
     "随机对一个敌方随从造成\n$4点伤害。",
     {"damage": 4, "minion_only": True}),
    ("CATA_EVENT_110t6", "绿色守护巨龙的精华", 6,
     "召唤一条8/8的龙。施放所有接邻的守护巨龙的精华。",
     {"summon_atk": 8, "summon_hp": 8, "summon_count": 1}),
    ("DINO_428", "巨鳗面具", 7,
     "将一个随从的属性值变为8/10并使其获得<b>吸血</b>。随机迫使一个敌方随从攻击该随从。",
     {"buff_atk": 8, "buff_hp": 10}),
    ("WW_092", "液力压裂", 1,
     "检视你的牌库底的三张牌，抽其中一张，摧毁其余牌。",
     {"draw": 1}),
    ("SCH_235", "衰变飞弹", 1,
     "随机向敌方随从发射三枚飞弹，使其变形成为法力值消耗减少（1）点的随从。",
     {"known": True}),
    ("BE_250", "诺甘农的圆盘", 2,
     "将你牌库中的所有法术牌移至牌库顶。每回合你可以选择从牌库顶或牌库底抽牌。",
     {"draw": 1}),
    ("BT_002", "咒术洪流", 4,
     "使你牌库中所有法术牌的法力值消耗减少（1）点。",
     {"cost_delta_self": -1}),
    ("NX2_001", "撕裂现实", 4,
     "随机将2张来自过去的法师法术牌置入你的手牌，其法力值消耗减少（2）点。",
     {"draw": 2}),
    ("BRMA14_11", "充能", 0,
     "填满所有空的法力水晶。",
     {"mana": 10}),
]

# 新 pattern 不该误伤的文本（同名/近似写法，但语义不同）
NEGATIVE = [
    # 古神在上：固定费随机召唤，不该被晶化魔网的拼接锚命中
    ("BT_003", "随机召唤一个法力值消耗为（3）的随从。"),
    # 普通伤害：不该被迸发魔网命中（没有溢出条款）
    ("GVG_001x", "随机对一个敌方随从造成4点伤害。"),
]


class Patch17ParseTest(unittest.TestCase):
    """17 张牌在真实效果表 + 真实内置规则下全部 known=True。"""

    def test_all_known_and_fields(self) -> None:
        for cid, name, cost, text, expected in CASES:
            with self.subTest(card=name):
                eff = model.parse_effect(Card(id=cid, name=name, type="SPELL", cost=cost, text=text))
                self.assertTrue(eff.known, f"{name} 仍被判成未建模")
                for key, value in expected.items():
                    self.assertEqual(getattr(eff, key), value, f"{name} 的 {key}")

    def test_new_patterns_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        # 去重后的「本批新规则名」；表里有重名旧规则（如「撕裂现实」原本就在），只按本批名义数
        wanted = ("晶化魔网", "迸发魔网", "撕裂现实", "液力压裂", "诺甘农的圆盘", "衰变飞弹",
                  "青铜守护巨龙的精华", "绿色守护巨龙的精华", "维持时间线", "回溯时间线", "回荡恐怖")
        seen = {}
        for p in raw.get("patterns") or []:
            if p.get("name") in wanted and p.get("name") not in seen:
                seen[p["name"]] = p
        self.assertEqual(len(seen), 11, "新 pattern 数不对")
        pats = list(seen.values())
        for _, text in NEGATIVE:
            for pat in pats:
                with self.subTest(rule=pat["name"], text=text):
                    self.assertIsNone(re.search(pat["regex"], text),
                                      f"{pat['name']} 误伤了: {text}")


class PlaceholderGuardTest(unittest.TestCase):
    """{0} 占位符不该让内置正则把默认值当成真实数值（防止抉择牌被静默高估）。"""

    def test_damage_placeholder_not_taken(self) -> None:
        # 通识强袭：「造成${0}点伤害」——真实伤害由对局选项决定，不该按4入账
        eff = model.parse_effect(Card(id="ETC_210", name="通识强袭", type="SPELL",
                                      text="<b>吸血</b>。造成${0}点伤害，召唤{1}个{2}/{3}的图腾。"))
        self.assertEqual(eff.damage, 0)

    def test_buff_placeholder_not_taken(self) -> None:
        eff = model.parse_effect(Card(id="FIR_914", name="复苏之泉", type="SPELL",
                                      text="使一个友方随从获得+{0}/+{0}。"))
        self.assertEqual((eff.buff_atk, eff.buff_hp), (0, 0))

    def test_draw_placeholder_not_taken(self) -> None:
        eff = model.parse_effect(Card(id="FIR_911", name="复苏之池", type="SPELL",
                                      text="抽{0}张牌。"))
        self.assertEqual(eff.draw, 0)


class RealDbRegressionTest(unittest.TestCase):
    """真实卡牌库上，这批牌真的 known=True，且 known 总数不回退。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_batch_cards_known(self) -> None:
        for cid, name, *_ in CASES:
            card = self.db.by_id.get(cid)
            if card is None:
                continue
            with self.subTest(card=name):
                self.assertTrue(model.parse_effect(card).known, f"{name}({cid}) 在真实库里仍未建模")

    def test_known_count_never_goes_back(self) -> None:
        known = sum(1 for c in self.db.by_id.values() if model.parse_effect(c).known)
        self.assertGreaterEqual(known, 14981)


if __name__ == "__main__":
    unittest.main()
