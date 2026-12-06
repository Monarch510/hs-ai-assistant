"""灵质（CAP_805t）的复活数量随对局浮动，按「已知但不可量化」处理。

规则原本写的是 summon_count:1 / scope:friendly，这两个字段都不参与 known
判定，牌一直显示未建模；复活的又是被灵质处决消灭的友方随从，数量解析时
根本不知道，给 1 是编的。改成 scope:none 占位，与亡灵腐液/直面托维尔同口径。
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


class LingzhiTest(unittest.TestCase):
    def test_lingzhi_is_modelled(self):
        eff = _effect("CAP_805t")
        self.assertTrue(eff.known)

    def test_lingzhi_does_not_claim_a_fixed_summon_count(self):
        eff = _effect("CAP_805t")
        self.assertEqual((eff.summon_atk, eff.summon_hp), (0, 0))

    def test_execute_spell_stays_modelled(self):
        # 灵质处决（本体）是消灭全部随从，不能被灵质的规则串到
        eff = _effect("CAP_805")
        self.assertTrue(eff.known)
        self.assertTrue(eff.destroy)

    def test_other_resurrection_text_does_not_match(self):
        # 亡灵腐液是「召唤一个在本局对战中死亡的友方随从」，与灵质不同句
        eff = _effect("CFM_621t37")
        self.assertNotIn("灵质", eff.note)
        self.assertTrue(eff.known)


class PendingPruneTest(unittest.TestCase):
    def test_lingzhi_row_is_pruned_once_known(self):
        tmp = tempfile.mkdtemp(prefix="hsai_pending_")
        path = os.path.join(tmp, "effects_pending.jsonl")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": "CAP_805t", "name": "灵质", "cost": 3,
                                 "type": "SPELL", "text": "重新召唤被本次灵质处决消灭的所有友方随从。"},
                                ensure_ascii=False) + "\n")
        old = effects_pending.PENDING_PATH
        effects_pending.PENDING_PATH = path
        try:
            rows = effects_pending.load_pending(prune=True, cards_db=DB)
        finally:
            effects_pending.PENDING_PATH = old
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
