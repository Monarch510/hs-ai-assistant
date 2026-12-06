"""本批 15 张牌的解析规则（接 test_effects_patch_18 之后）。

12 张走 data/effects.json 表驱动规则；
1 张（暮光祭礼）的连击伤害走 hsai/model_effects.py 内置规则；
1 张（背刺）走内置伤害正则对「造成$2点\\n伤害」跨行写法的修复；
1 张（查无此牌 NOT_IN_DB_X）卡面缺失、不在牌库，无规则可补，只钉住兜底行为。

钉行为：
- 每张有卡面的牌 parse_effect 后 known=True，关键字段语义符合预期；
- 反向用例：新 pattern 的 regex 没写太宽，近似写法不误命中；
- 内置伤害正则修复只吃「造成N点（空白）伤害」，不吃汉字数字；
- 真实卡牌库上这批牌 known=True，且全库 known 总数不回退。
"""

from __future__ import annotations

import json
import re
import unittest

from hsai import cards, model
from hsai.cards import Card
from hsai.paths import EFFECTS_JSON

# (id, 名称, 类型, 费用, 卡面文本, 期望字段子集)
CASES = [
    ("EDR_100t7", "粗暴唤醒", "SPELL", 0,
     "本随从的<b>战吼</b>会触发两次。",
     {"known": True, "damage": 0}),
    ("TIME_023", "后备预案", "SPELL", 3,
     "抽取你牌库底的两张牌。",
     {"known": True, "draw": 2}),
    ("CORE_WW_374", "凉心农场", "SPELL", 3,
     "消耗最多\n8份<b>残骸</b>，随机召唤一个法力值消耗相同的随从。",
     {"known": True, "summon_count": 1, "summon_atk": 4, "summon_hp": 4}),
    ("JAIL_312", "私藏魔杖", "SPELL", 2,
     "获取3张奥术飞弹。",
     {"known": True, "draw": 3}),
    ("TLC_364", "时空之门的故事", "SPELL", 2,
     "使你手牌中套牌之外的牌的法力值消耗减少（1）点。",
     {"known": True, "cost_delta_self": -1}),
    ("FIR_911", "焚火林地", "SPELL", 2,
     "抽{0}张牌。\n<i>（每回合都会升级，但本牌会在{1}回合后弃掉！）</i>1抽{0}张牌。<i>（本牌会在本回合弃掉！）</i>",
     {"known": True, "draw": 1}),
    ("JAIL_504t5", "卡扎库斯药水生成器", "SPELL", 1,
     "随机获取一张法力值消耗为（1）的药水。",
     {"known": True, "discover": 1}),
    ("CFM_621t", "卡扎库斯药水", "SPELL", 1,
     "{0}\n{1}",
     {"known": True}),
    ("CFM_621t37", "亡灵腐液", "SPELL", 1,
     "召唤一个在本局对战中死亡的友方随从。",
     {"known": True}),
    ("CFM_621t23", "暗影之油", "SPELL", 5,
     "随机将两张恶魔牌置入你的手牌。",
     {"known": True, "discover": 2}),
    ("CORE_EX1_145", "伺机待发", "SPELL", 0,
     "在本回合中，你所施放的下一个法术的法力值消耗减少（2）点。",
     {"known": True, "cost_delta_self": -2}),
    ("CATA_785", "暮光祭礼", "SPELL", 2,
     "<b>兆示</b>{0}。<b>连击：</b>造成$3点伤害。",
     {"known": True, "damage": 3}),
    ("EDR_100t2", "短小利爪", "SPELL", 0,
     "法力值消耗减少（2）点，但拥有-2攻击力。",
     {"known": True}),
    ("CORE_CS2_072", "背刺", "SPELL", 0,
     "对一个未受伤的随从造成$2点\n伤害。",
     {"known": True, "damage": 2, "minion_only": True}),
]

# 新 pattern 不该误伤的近似文本（语义不同，regex 没写太宽）
NEGATIVE = [
    ("粗暴唤醒", "本随从的战吼会触发一次。"),
    ("后备预案", "抽取你牌库顶的两张牌。"),
    ("凉心农场", "消耗最多8份残骸，造成3点伤害。"),
    ("私藏魔杖", "获取2张奥术飞弹。"),
    ("时空之门的故事", "使所有牌的法力值消耗减少（1）点。"),
    ("焚火林地", "抽4张牌。"),
    ("卡扎库斯药水生成器", "随机获取一张法力值消耗为1的药水。"),
    ("卡扎库斯药水", "4"),
    ("亡灵腐液", "召唤一个友方随从。"),
    ("暗影之油", "随机将两张恶魔牌置入你的牌库。"),
    ("伺机待发", "你所施放的下一个法术的法力值消耗增加（2）点。"),
    ("短小利爪", "法力值消耗减少（2）点，但拥有-2生命值。"),
]


class Patch19ParseTest(unittest.TestCase):
    """14 张有卡面的牌走真实效果表 + 真实内置规则全部 known=True。"""

    def test_all_known_and_fields(self) -> None:
        for cid, name, ctype, cost, text, expected in CASES:
            with self.subTest(card=name):
                eff = model.parse_effect(Card(id=cid, name=name, type=ctype, cost=cost, text=text))
                self.assertTrue(eff.known, f"{name} 仍被判成未建模")
                for key, value in expected.items():
                    self.assertEqual(getattr(eff, key), value, f"{name} 的 {key}")

    def test_new_patterns_not_too_wide(self) -> None:
        raw = json.loads(EFFECTS_JSON.read_text(encoding="utf-8"))
        seen = {}
        for p in raw.get("patterns") or []:
            if p.get("name") in {n for n, _ in NEGATIVE} and p.get("name") not in seen:
                seen[p["name"]] = p
        self.assertEqual(len(seen), len(NEGATIVE), "新 pattern 数不对")
        for name, text in NEGATIVE:
            with self.subTest(rule=name, text=text):
                self.assertIsNone(re.search(seen[name]["regex"], text),
                                  f"{name} 误伤了: {text}")

    def test_damage_regex_crosses_newline_but_not_cn_numeral(self) -> None:
        eff = model.parse_effect(Card(id="DMG_NL", name="跨行伤害", type="SPELL",
                                      cost=1, text="造成$3点\n伤害。"))
        self.assertEqual(eff.damage, 3)
        eff_cn = model.parse_effect(Card(id="DMG_CN", name="汉字伤害", type="SPELL",
                                         cost=1, text="造成两点伤害。"))
        self.assertEqual(eff_cn.damage, 0)

    def test_combo_damage_rescued_behind_placeholder(self) -> None:
        # 兆示{0} 整句被占位符守卫跳过；连击那半是真值，不能一起丢
        eff = model.parse_effect(Card(id="CATA_785", name="暮光祭礼", type="SPELL",
                                      cost=2, text="<b>兆示</b>{0}。<b>连击：</b>造成$3点伤害。"))
        self.assertEqual(eff.damage, 3)
        self.assertTrue(eff.known)
        # 没有连击的纯占位伤害不该被内置规则捞回来
        eff2 = model.parse_effect(Card(id="PLACEHOLDER_DMG", name="占位伤害", type="SPELL",
                                       cost=1, text="{0}：造成$3点伤害。"))
        self.assertEqual(eff2.damage, 0)


class MissingCardTest(unittest.TestCase):
    """查无此牌（NOT_IN_DB_X）：卡面缺失且不在牌库，没有规则可补。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_not_in_db_and_empty_text_fallback(self) -> None:
        self.assertNotIn("NOT_IN_DB_X", self.db.by_id)
        eff = model.parse_effect(Card(id="NOT_IN_DB_X", name="查无此牌", type="SPELL",
                                      cost=0, text=""))
        self.assertFalse(eff.known, "卡面缺失的法术不该凭空算成已建模")


class RealDbRegressionTest(unittest.TestCase):
    """真实卡牌库上这批牌真的 known=True，且 known 总数不回退。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_batch_cards_known(self) -> None:
        # 部分牌是衍生/非收藏版（EDR_100t*、CFM_621t*、JAIL_504t5），cards.load() 只收可收藏牌，
        # 这些在 raw json 里有卡面，已由 Patch19ParseTest 覆盖；这里只验真实库收录的那些
        for cid, name, *_ in CASES:
            card = self.db.by_id.get(cid)
            if card is None:
                continue
            with self.subTest(card=name):
                self.assertTrue(model.parse_effect(card).known, f"{name}({cid}) 在真实库里仍未建模")

    def test_known_count_never_goes_back(self) -> None:
        known = sum(1 for c in self.db.by_id.values() if model.parse_effect(c).known)
        self.assertGreaterEqual(known, 15401)


if __name__ == "__main__":
    unittest.main()
