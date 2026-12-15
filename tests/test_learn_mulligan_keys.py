"""默认留牌优化键：确定性 + 无死键。

engine._mulligan_phase 是逐张调用 mulligan.advise（prediction=None、opp_tags=()），
所以留牌权重的测量口径就固定成这条：读不到的键写进默认列表只会让爬山空转，甚至
把随机波动记成 report.accepts。这里钉三件事：
  1) 同一输入连测两次，分数必须完全一致（4a 批把自对弈随机接到种子 rng 之后）；
  2) 测量路径不许落到全局 random（全局随机会让 1) 变成偶然而不是不变量）；
  3) DEFAULT_MULLIGAN_KEYS 里每一个键，在该口径下都要能改变测量结果。
"""

from __future__ import annotations

import unittest
from unittest import mock

from hsai import cards as cards_mod
from hsai import learn_optimize, mulligan, model_units
from hsai.cards import Card
from hsai.meta import Archetype, MetaDB


def _fixture_meta(db) -> MetaDB:
    """两个自建原型。不读 data/meta/ —— 内容取决于用户导入了什么。"""
    mage = [c.id for c in db.standard_pool("MAGE") if c.name and not db.is_token(c.id)][:5]
    war = [c.id for c in db.standard_pool("WARRIOR") if c.name and not db.is_token(c.id)][:5]
    return MetaDB([
        Archetype(id="m", name="节奏法", card_class="MAGE", prior=0.5,
                  cards={c: 2 for c in mage}, source="import"),
        Archetype(id="w", name="节奏战", card_class="WARRIOR", prior=0.5,
                  cards={c: 2 for c in war}, source="import"),
    ], db)


def _advice(cards, card: Card, weights: dict[str, float], is_first: bool = True) -> dict:
    """复刻 engine._mulligan_phase 的调用形状：逐张、无预判、无对手标签。"""
    return mulligan.advise([card], cards=cards, prediction=None, our_tags=(),
                           is_first=is_first, weights=weights)[0]


class MulliganKeysLiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.base = dict(mulligan.DEFAULT_WEIGHTS)

    def setUp(self) -> None:
        # 0-7 费随从 + 同费武器，先后手各一次——覆盖测量路径会遇到的整档。
        self.probe = [
            Card(id=f"T{cost}", name=f"{cost}费", cost=cost) for cost in range(8)
        ] + [
            Card(id=f"T{cost}W", name=f"{cost}费武器", cost=cost, type="WEAPON", durability=2)
            for cost in range(8)
        ]

    def _flipped_by(self, key: str, value: float) -> list[str]:
        """把 key 直接设成 value 时，逐张口径里被翻动留/换的牌。"""
        cand = dict(self.base)
        cand[key] = value
        hits = []
        for card in self.probe:
            for is_first in (True, False):
                before = _advice(self.db, card, self.base, is_first)
                after = _advice(self.db, card, cand, is_first)
                if before["action"] != after["action"]:
                    hits.append(f"{card.name}{'武器' if card.type == 'WEAPON' else ''}"
                                f"/{'先' if is_first else '后'}")
        return hits

    def _flipped_by_step(self, key: str) -> list[str]:
        """optimizer 真正会走的两步（基准值 ±3.0）能翻动的牌；两个方向取并集。"""
        step = 3.0
        return sorted(set(self._flipped_by(key, round(self.base[key] - step, 2)))
                      | set(self._flipped_by(key, round(self.base[key] + step, 2))))

    def test_default_keys_are_all_read_and_all_flip_a_decision(self) -> None:
        """每个默认键单点扰动都必须能翻动某张牌的留/换。

        口径与爬山一致：扰动幅度 = optimizer 的 step=3.0。翻不动 = 那一步必然不被
        接受 = 空转，所以新加默认键必须能在这里给出翻动证据。
        """
        self.assertTrue(learn_optimize.DEFAULT_MULLIGAN_KEYS, "默认键列表不能为空")
        for key in learn_optimize.DEFAULT_MULLIGAN_KEYS:
            with self.subTest(key=key):
                self.assertTrue(
                    self._flipped_by_step(key),
                    f"{key} 在 step=3.0 的两个方向上都翻不动任何牌，留在默认列表里只会空转")

    def test_moved_keys_are_not_in_the_default_list_anymore(self) -> None:
        """移出的键分两类，各自的证据不同——移出不是拍脑袋。

        unreadable：测量根本读不到（只在 opp_tags 非空 / situation 存在时读；
        duplicate_penalty 逐张调用时 seen 到不了 1），给极端值 0.0 也不动。
        step_inert：读得到但 step 空转——整档的分数离留牌线（60）至少 4 分，
        基准值 ±3.0 两个方向扫遍都不翻。（cost_0/2/3/5 同样 step 空转，但把权重
        推到 +100 / -100 这种极端值能翻，属于「可接线的键」，只是不在默认列表里。）
        """
        unreadable = ("vs_aggro_cheap", "vs_aggro_expensive", "keep_aoe_vs_aggro",
                      "keep_removal_vs_aggro", "keep_taunt_vs_aggro", "keep_heal_vs_aggro",
                      "vs_control_cheap", "vs_control_expensive", "keep_value_vs_control",
                      "duplicate_penalty")
        step_inert = ("cost_0", "cost_1", "cost_2", "cost_3", "cost_5", "cost_6", "cost_7")
        for key in unreadable + step_inert:
            self.assertNotIn(key, learn_optimize.DEFAULT_MULLIGAN_KEYS,
                             f"{key} 不该出现在默认列表里")
            self.assertIn(key, self.base, f"{key} 不在 mulligan.DEFAULT_WEIGHTS 里，键名对不上")
        for key in unreadable:
            with self.subTest(key=key):
                self.assertEqual(
                    self._flipped_by(key, 0.0), [],
                    f"{key} 在无对手标签的测量口径下翻动了牌，说明它其实读得到，该接回默认列表")
        for key in step_inert:
            with self.subTest(key=key):
                self.assertEqual(
                    self._flipped_by_step(key), [],
                    f"{key} 在 step=3.0 下能翻动牌：它不是 step 空转，该放回默认列表")


class MulliganMeasurementDeterminismTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.meta = _fixture_meta(cls.db)

    def _measure(self, candidate: dict[str, float], games: int = 1) -> tuple[float, int]:
        return learn_optimize.mirror_winrate(
            self.db, self.meta, {}, {}, games=games, seed=9,
            mulligan_weights=dict(mulligan.DEFAULT_WEIGHTS),
            candidate_mulligan=candidate,
        )

    def test_same_input_scores_identically_twice(self) -> None:
        a = self._measure({"cost_1": 0.0})
        b = self._measure({"cost_1": 0.0})
        self.assertEqual(a, b, f"同一输入连测两次必须完全相同，实际 {a} vs {b}")

    def test_measurement_is_not_a_constant_function(self) -> None:
        """确定性不能是靠「恒为常数」换来的：同一个种子下改权重，分数要能变。

        用 second_player_bonus=60.0 当对照：它把后手 4 费牌的留牌判断整个推过去，
        实测 0.5 -> 0.75。默认键的 ±step 在 8 局里是测不出来的（真差异小、样本噪声
        大），所以「键有效」由逐张决策口径的用例去钉，这里只证明测量有响应。
        """
        base = self._measure({"second_player_bonus": float(mulligan.DEFAULT_WEIGHTS["second_player_bonus"])},
                             games=2)
        moved = self._measure({"second_player_bonus": 60.0}, games=2)
        self.assertNotEqual(base, moved, "改权重没能改变测量分数，测量路径没接上")

    def test_measurement_never_falls_back_to_global_random(self) -> None:
        """测量路径里的随机不能落到全局 random。

        引擎只有在随机召唤时抽牌池（model_units.summon_random_minion 的 `rng or random`），
        所以把 model_units.random 换成会炸的哨兵：rng 没接上（Board(rng=None)）时它被调用，
        用例直接红；接上了就一次都不碰。这两局没触发召唤，哨兵只是把「没触发时也可能
        落到全局」这条暗路堵死，属于确定性前置条件的守卫。
        """
        class _Boom:
            def choice(self, pool):
                raise AssertionError("随机召唤打到了全局 random，没走种子 rng")

        with mock.patch.object(model_units, "random", _Boom()):
            self.assertEqual(self._measure({"cost_1": 0.0}), self._measure({"cost_1": 0.0}))


if __name__ == "__main__":
    unittest.main()
