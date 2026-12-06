"""暮光侵扰 / 拦住他们！/ 克苏恩的领域 / 寻求平衡真实卡解析回归钉子。

前两张由 parse_effect 内置规则解析，后两张靠 effects.json 表规则；
本文件只防「本来能解析的牌被改坏」的回归，不新增规则断言。
"""

import unittest

from hsai import cards
from hsai.model_effects import parse_effect

DB = cards.load()


def _effect(card_id):
    card = DB.get(card_id)
    if card is None:
        raise unittest.SkipTest("卡牌库缺 %s" % card_id)
    return parse_effect(card)


class ParseRegressionTest(unittest.TestCase):
    def test_twilight_disruption(self):
        # 抉择另一支的「召唤 2 费随从」被近似成 summon_self/1 个，属已知近似
        eff = _effect("EDR_463")
        self.assertTrue(eff.known)
        self.assertTrue(eff.destroy)
        self.assertEqual(eff.min_atk, 3)
        self.assertEqual(eff.scope, "target")

    def test_stop_them(self):
        eff = _effect("JAIL_913")
        self.assertTrue(eff.known)
        self.assertEqual((eff.buff_atk, eff.buff_hp), (5, 5))

    def test_greater_healing_potion_unaffected(self):
        eff = _effect("CORE_CFM_604")
        self.assertEqual(eff.heal, 12)
        self.assertEqual(eff.draw, 1)
        self.assertFalse(eff.destroy)

    def test_cThuns_domain(self):
        # 复数目标没进 Effect，这里只钉住数值字段保持可见
        eff = _effect("BE_013t2")
        self.assertTrue(eff.known)
        self.assertEqual((eff.buff_atk, eff.buff_hp), (2, 2))

    def test_seek_balance_quest(self):
        eff = _effect("TLC_817")
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")
        self.assertEqual(eff.damage, 0)
        self.assertEqual(eff.heal, 0)
