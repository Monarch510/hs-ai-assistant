"""工作单待补牌（第 49 批）：表驱动规则建模与守卫。

建模牌断言 known 与关键字段；不建模牌断言 known=False 且 note 不变，
防止以后被过宽正则误命中；守卫测试遍历全卡库确认新增规则只命中目标牌。
"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.model import parse_effect


# 本批建模 / 不建模的目标牌
MODELED = {
    "DINO_433", "WORK_004", "WW_334", "END_005",
    "WW_806", "WW_001t18", "TTN_081",
}
UNMODELED = {
    "CAP_405tb3", "TLC_830", "WW_053", "VAC_916",
    "WW_348", "WW_052t2",
}
ALL_IDS = MODELED | UNMODELED


class Patch49Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def eff(self, card_id: str):
        card = self.db.get(card_id)
        self.assertIsNotNone(card, f"卡库缺少 {card_id}")
        return parse_effect(card)

    # ---- 建模牌：关键字段 ----

    def test_dino_433(self) -> None:
        eff = self.eff("DINO_433")
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_costs, [6, 4, 2])
        # 嘲讽属性无字段，note 说明未建模

    def test_work_004(self) -> None:
        eff = self.eff("WORK_004")
        self.assertTrue(eff.known)
        self.assertEqual(eff.draw, 1)
        # 洗牌与减费无字段，note 说明近似

    def test_ww_334(self) -> None:
        eff = self.eff("WW_334")
        self.assertTrue(eff.known)
        self.assertEqual(eff.armor, 6)
        # 发掘无字段，note 说明

    def test_end_005(self) -> None:
        eff = self.eff("END_005")
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_costs, [4])
        # 残骸/流放追加召唤未建模，note 说明

    def test_ww_806(self) -> None:
        eff = self.eff("WW_806")
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_count, eff.summon_atk, eff.summon_hp), (2, 1, 1))
        # 潜行无字段，note 说明

    def test_ww_001t18(self) -> None:
        eff = self.eff("WW_001t18")
        self.assertTrue(eff.known)
        self.assertEqual(eff.mana, 2)
        # 幸运币按本回合 +2 费近似，note 说明

    def test_ttn_081(self) -> None:
        eff = self.eff("TTN_081")
        self.assertTrue(eff.known)
        self.assertEqual(eff.draw, 3)
        # 身材与 1 费减费未建模，note 说明

    # ---- 不建模牌：逐张固定 known=False 与 note ----

    def test_unmodeled_cards(self) -> None:
        # 每张单独断言，失败时能定位到具体卡
        reasons = {
            "CAP_405tb3": "卡面只有 {0}{1} 占位符，无可解析效果",
            "TLC_830": "任务牌，Effect 无任务字段",
            "WW_053": "复制张数取决于对手上回合出牌，且无复制到手牌字段",
            "VAC_916": "给角色圣盾，Effect 无圣盾字段",
            "WW_348": "3/2/1 分摊伤害；apply_effect 的 random_enemy 把全部伤害打到一个目标，"
                      "记 damage:6 会高估单点，故不建模",
            "WW_052t2": "召唤数量取决于「余下」的萤光虫，且卡面含 {0} 占位",
        }
        for card_id, reason in reasons.items():
            with self.subTest(card_id=card_id, reason=reason):
                eff = self.eff(card_id)
                self.assertIs(eff.known, False)
                self.assertEqual(eff.note, "效果未能建模")

    # ---- 守卫：新增正则只命中目标牌 ----

    def test_new_rules_only_hit_targets(self) -> None:
        # 每条新规则的正则都锚定到唯一一张目标牌；遍历全卡库确认
        # 除目标牌外，没有别的牌因为新规则变成 known 或拿到新字段。
        # 做法：用未打补丁的 Effect 做基线不可行（规则表是运行时读取），
        # 这里改为直接校验每条新规则正则在全卡库的命中集合 == {目标 id}。
        from hsai import model

        targets = {
            "守卫执勤": "DINO_433",
            "旅社谍战": "WORK_004",
            "加固护板": "WW_334",
            "旧时回响": "END_005",
            "潜踪群蛇": "WW_806",
            "钱袋": "WW_001t18",
            "颤地觉醒": "TTN_081",
        }
        patterns = model.effect_table().get("patterns") or []
        by_name = {p.get("name"): p for p in patterns}
        # 清洗口径与 parse_effect 一致：去富文本/$/#、{n}→4
        import re

        def clean(text: str) -> str:
            return re.sub(r"\{\d+\}", "4",
                          re.sub(r"<[^>]+>", "", text or "").replace("$", "").replace("#", ""))

        for name, target_id in targets.items():
            with self.subTest(rule=name):
                self.assertIn(name, by_name, f"规则表缺少 {name}")
                regex = by_name[name].get("regex", "")
                hits = {card.id for card in self.db.by_id.values()
                        if re.search(regex, clean(card.text))}
                self.assertEqual(hits, {target_id},
                                 f"规则 {name} 命中了非目标牌: {hits - {target_id}}")

    def test_target_ids_unique(self) -> None:
        # 目标 id 在卡库中唯一（同名/同 id 之外无重复条目）
        db = self.db
        for card_id in ALL_IDS:
            with self.subTest(card_id=card_id):
                self.assertIsNotNone(db.get(card_id))


if __name__ == "__main__":
    unittest.main()
