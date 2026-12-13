"""复盘材料：逐回合明细要能报空过/英雄技能浪费/留牌偏差，并渲染成六块文本。"""

import unittest
from types import SimpleNamespace

from hsai import advisor, review


class SummarizeNewRulesTest(unittest.TestCase):
    def test_idle_turn_is_reported(self):
        out = review.summarize({"turns": [{"turn": 3, "playable": 2, "actions": []}]})
        self.assertTrue(any("空过回合" in x for x in out), out)

    def test_last_idle_turn_not_reported_when_we_won(self):
        # 对手提前投降时最后一回合没轮到我们出牌，不算空过
        out = review.summarize({"result": "win", "turns": [
            {"turn": 16, "playable": 2, "actions": []}]})
        self.assertFalse(any("空过回合" in x for x in out), out)

    def test_last_idle_turn_reported_when_we_lost(self):
        out = review.summarize({"result": "loss", "turns": [
            {"turn": 16, "playable": 2, "actions": []}]})
        self.assertTrue(any("空过回合" in x for x in out), out)

    def test_hero_power_on_surviving_minion_is_wasted(self):
        out = review.summarize({"turns": [{"turn": 4, "hero_targets": [
            {"damage": 1, "target_hp": 5, "target_name": "捉鬼专家"}]}]})
        self.assertTrue(any("英雄技能浪费" in x for x in out), out)

    def test_hero_power_to_face_is_not_wasted(self):
        # 1 点打脸是正常推进斩杀，不能算「点高血随从」；本局 T13/T15 就被误报过
        out = review.summarize({"turns": [{"turn": 13, "hero_targets": [
            {"damage": 1, "target_hp": 30, "target_name": "复仇古尔丹",
             "target_is_hero": True}]}]})
        self.assertFalse(any("英雄技能浪费" in x for x in out), out)

    def test_mulligan_diff_only_when_disagrees(self):
        mul = {"kept": [{"id": "A", "name": "火焰箭"}],
               "advice": [{"id": "A", "name": "火焰箭", "action": "toss", "score": 56},
                          {"id": "B", "name": "萨维斯", "action": "keep", "score": 80}]}
        out = review.summarize({"mulligan": mul})
        self.assertTrue(any("留牌与引擎不同" in x for x in out), out)

    def test_mulligan_diff_silent_when_agree(self):
        mul = {"kept": [{"id": "A", "name": "火焰箭"}],
               "advice": [{"id": "A", "name": "火焰箭", "action": "keep", "score": 80}]}
        self.assertFalse(any("留牌" in x for x in review.summarize({"mulligan": mul})))


class RenderWorkOrderTest(unittest.TestCase):
    def _rev(self):
        return {
            "our_class": "MAGE", "opp_class": "PRIEST", "result": "loss", "turns": 13,
            "ts": "2026-12-06T17:20:41",
            "mulligan": {
                "is_first": False,
                "hand": [{"id": "A", "name": "融冰而出"}],
                "kept": [{"id": "A", "name": "融冰而出"}],
                "advice": [{"id": "A", "name": "融冰而出", "action": "keep", "score": 80}],
            },
            "turn_details": [{
                "turn": 4, "hand": 6, "our_hp": 30, "opp_hp": 30,
                "advice_detail": ["火焰冲击打捉鬼专家"],
                "actions": ["打出 融冰而出"],
                "discovers": [{"source": "融冰而出",
                               "options": [{"name": "始生浮龙"}, {"name": "祈雨元素"}],
                               "picked": [{"name": "始生浮龙"}]}],
            }],
            "findings": ["空过回合：第 2 回合"],
            "issues": ["引擎把资源牌当成亏手牌"],
        }

    def test_work_order_has_task_facts_pending_and_tail(self):
        rows = [{"id": "BE_EVENT_106", "name": "奥术封印", "cost": 4, "type": "SPELL",
                 "card_class": "DRUID", "text": "获得一个空的法力水晶。"}]
        out = review.render_work_order(self._rev(), rows)
        for block in ("【任务】", "【素材一】本局事实", "【素材二】待补牌", "【自检】",
                      "留牌：", "发现：", "明细：data/games/2026-12-06T17-20-41.json"):
            self.assertIn(block, out)
        self.assertIn("融冰而出", out)
        self.assertIn("始生浮龙", out)
        self.assertIn("奥术封印", out)
        self.assertIn("获得一个空的法力水晶", out)
        self.assertIn("2026-12-06T17:20:41", out)

    def test_work_order_without_review_still_has_pending(self):
        out = review.render_work_order({}, [{"id": "T_ONE", "name": "神秘法术",
                                             "cost": 3, "type": "SPELL", "text": "造成3点伤害。"}])
        self.assertIn("【素材二】待补牌", out)
        self.assertNotIn("【素材一】本局事实", out)

    def test_empty_work_order_renders_nothing(self):
        self.assertEqual(review.render_work_order({}, []), "")


class TurnExtrasTest(unittest.TestCase):
    """对手出牌发生在自己的回合（我方回合号 -1），不能按回合号相等去抓。"""

    def test_opp_actions_use_previous_turn(self):
        st = SimpleNamespace(
            turn=8,
            feed=[
                {"turn": 7, "who": "opp", "name": "托维尔先锋"},
                {"turn": 6, "who": "opp", "name": "更早的动作"},
                {"turn": 8, "who": "our", "name": "秘魔刃豹"},
            ],
            turn_actions={8: ["打出 秘魔刃豹"]},
            choice_picks=[],
            turn_hero_targets={},
        )
        extras = advisor._turn_extras(st, {"lines": [{"title": "打出 A"}]})
        self.assertEqual(extras["opp_actions"], ["托维尔先锋"])
        self.assertEqual(extras["actions"], ["打出 秘魔刃豹"])
        self.assertEqual(extras["advice_detail"], ["打出 A"])


if __name__ == "__main__":
    unittest.main()
