"""假证精华（CAP_405t7）与紫罗兰条令（JAIL_735）补规则。

两张都是「效果真实但引擎没有对应字段」的牌：
- 假证精华只减手牌里的随从牌，cost_delta_self 不分牌型，按全手牌近似；
- 紫罗兰条令召唤的 8 费随从身材不可知，按「费用≈攻防」近似，重复一次
  的条件（本回合施放 3 个其他法术）解析时也判不了，只记 1 次。
"""

import json
import os
import tempfile
import unittest

from hsai import cards, effects_pending
from hsai.model_effects import parse_effect

DB = cards.load()


def _effect(card_id):
    card = DB.get(card_id)
    if card is None:
        raise unittest.SkipTest("卡牌库缺 %s" % card_id)
    return parse_effect(card)


class FakeEvidenceTest(unittest.TestCase):
    def test_fake_evidence_is_modelled(self):
        eff = _effect("CAP_405t7")
        self.assertTrue(eff.known)
        self.assertEqual(eff.cost_delta_self, -2)

    def test_other_hand_cost_text_does_not_match(self):
        # 时空之门的故事减的是「套牌之外的牌」，与手牌随从不是一句
        eff = _effect("TLC_364")
        self.assertEqual(eff.cost_delta_self, -1)


class VioletDecreeTest(unittest.TestCase):
    def test_violet_decree_is_modelled(self):
        eff = _effect("JAIL_735")
        self.assertTrue(eff.known)
        self.assertEqual((eff.summon_count, eff.summon_atk, eff.summon_hp), (1, 8, 8))

    def test_minion_summon_text_does_not_match(self):
        # 晶化魔网是「随机召唤…并触发」，不能被紫罗兰条令的规则串到
        eff = _effect("MEND_502")
        self.assertTrue(eff.known)
        # 按费用走标准池：晶化魔网召唤 1 个 4 费随从，不再用 4/4 身材占位
        self.assertEqual((eff.summon_n, eff.summon_cost, eff.summon_atk, eff.summon_hp),
                         (1, 4, 0, 0))


class PendingPruneTest(unittest.TestCase):
    def test_both_rows_are_pruned_once_known(self):
        tmp = tempfile.mkdtemp(prefix="hsai_pending_")
        path = os.path.join(tmp, "effects_pending.jsonl")
        rows = [
            {"id": "CAP_405t7", "name": "假证精华", "cost": 0, "type": "SPELL",
             "text": "使你手牌中随从牌的法力值消耗减少（2）点。"},
            {"id": "JAIL_735", "name": "紫罗兰条令", "cost": 7, "type": "SPELL",
             "text": "预备。召唤一个法力值消耗为（8）的随从。在本回合中，如果你施放过3个其他法术，重复一次。"},
        ]
        with open(path, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        old = effects_pending.PENDING_PATH
        effects_pending.PENDING_PATH = path
        try:
            left = effects_pending.load_pending(prune=True, cards_db=DB)
        finally:
            effects_pending.PENDING_PATH = old
        self.assertEqual(left, [])


if __name__ == "__main__":
    unittest.main()
