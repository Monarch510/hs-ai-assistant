"""工作单待补牌（第 50 批）：新增 2 条表规则并钉住其余 7 张不建模。

邪恶协议/团队协作补规则后 known=True 且拿到关键字段；积木魔像与美味奶酪
同句式但费用不同，回归断言其 known 不变；守卫测试遍历全卡库确认新正则只
命中目标牌；其余 7 张逐张断言 known=False 并写明不建模原因。
"""

from __future__ import annotations

import re
import unittest

from hsai import cards
from hsai.model import effect_table, parse_effect


MODELED = {"CAP_405t6", "MEND_900"}
UNMODELED = {
    "CAP_405t1", "CAP_405tb3", "WW_052t2",
    "TLC_830", "WW_053", "VAC_916", "WW_348",
}
ALL_IDS = MODELED | UNMODELED | {"MIS_314", "VAC_955t"}


class Patch50Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def eff(self, card_id: str):
        card = self.db.get(card_id)
        self.assertIsNotNone(card, f"卡库缺少 {card_id}")
        return parse_effect(card)

    # ---- 建模牌：关键字段 ----

    def test_evil_protocol(self) -> None:
        eff = self.eff("CAP_405t6")
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_n, 3)
        self.assertEqual(eff.summon_cost, 2)
        # 按标准池抽同费随从，具体身材由卡池决定，无字段

    def test_team_coordination(self) -> None:
        eff = self.eff("MEND_900")
        self.assertTrue(eff.known)
        self.assertEqual(eff.summon_count, 4)
        self.assertEqual(eff.summon_atk, 1)
        self.assertEqual(eff.summon_hp, 1)
        # 「获取」= 手牌 +4 无字段，未建模；这里只记召唤

    # ---- 回归：同句式但不该被新规则改写 ----

    def test_same_pattern_cards_unchanged(self) -> None:
        # 积木魔像（亡语召三个 1 费随从）本来就被别的规则命中，仍是 known=True；
        # 美味奶酪（召三个 1 费随从，每回合升级）仍未建模，仍是 known=False。
        # 邪恶协议正则写死「（2）」才不会把这两张 1 费牌串进来。
        self.assertIs(self.eff("MIS_314").known, True)
        self.assertIs(self.eff("VAC_955t").known, False)

    # ---- 守卫：新正则只命中目标牌 ----

    def test_new_rules_only_hit_targets(self) -> None:
        # 清洗口径与 parse_effect 一致：去富文本/$/#、{n}→4
        def clean(text: str) -> str:
            return re.sub(r"\{\d+\}", "4",
                          re.sub(r"<[^>]+>", "", text or "").replace("$", "").replace("#", ""))

        targets = {
            "邪恶协议": "CAP_405t6",
            "团队协作": "MEND_900",
        }
        by_name = {p.get("name"): p for p in (effect_table().get("patterns") or [])}
        for name, target_id in targets.items():
            with self.subTest(rule=name):
                self.assertIn(name, by_name, f"规则表缺少 {name}")
                regex = by_name[name].get("regex", "")
                hits = {card.id for card in self.db.by_id.values()
                        if re.search(regex, clean(card.text))}
                self.assertEqual(hits, {target_id},
                                 f"规则 {name} 命中了非目标牌: {hits - {target_id}}")

    # ---- 7 张保持不建模 ----

    def test_unmodeled_cards(self) -> None:
        reasons = {
            "CAP_405t1": "迫使随从互殴，Effect 无对应字段",
            "CAP_405tb3": "卡面「4回合后：{0}{1}」，占位符无具体效果",
            "WW_052t2": "「余下」数量随对局浮动，Effect 无对应字段",
            "TLC_830": "任务牌，Effect 无任务字段",
            "WW_053": "复制对手上回合每张牌，Effect 无对应字段",
            "VAC_916": "给圣盾，Effect 无圣盾字段",
            "WW_348": "3/2/1 随机分摊；random_enemy 是整笔伤害打单一目标，表达不了分摊",
        }
        for card_id, reason in reasons.items():
            with self.subTest(card_id=card_id, reason=reason):
                eff = self.eff(card_id)
                self.assertIs(eff.known, False)
                self.assertEqual(eff.note, "效果未能建模")

    def test_target_ids_unique(self) -> None:
        for card_id in ALL_IDS:
            with self.subTest(card_id=card_id):
                self.assertIsNotNone(self.db.get(card_id))


if __name__ == "__main__":
    unittest.main()
