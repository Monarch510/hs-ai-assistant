"""「真值独立于预测」的口径测试。

背景：拿预测值当真值写进对局记录，先验就会往自己预测的方向偏，形成自我
确认。这条回路已经移除（不再从对局记录自举原型）；这里只锁住仍保留的部分：
局末回顾给出**独立于先验**的真值，且衍生物不进 revealed。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from hsai import cards as cards_mod, infer, meta, state

FIXTURE = Path(__file__).parent / "fixtures" / "sample_game.log"


class RetrospectTest(unittest.TestCase):
    """局末回顾：用全部已见牌判「它到底是什么」。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        pool = [c.id for c in cls.db.standard_pool("MAGE")]
        cls.a_ids, cls.b_ids = pool[:3], pool[3:6]
        cls.meta = meta.MetaDB([
            meta.Archetype(id="a", name="法师·甲", card_class="MAGE", prior=0.5,
                           cards={c: 2 for c in cls.a_ids}),
            meta.Archetype(id="b", name="法师·乙", card_class="MAGE", prior=0.5,
                           cards={c: 2 for c in cls.b_ids}),
        ])
        cls.p = infer.DeckPredictor(cls.meta, cls.db)

    def test_full_match_is_trusted(self) -> None:
        t = self.p.retrospect("MAGE", self.a_ids)
        self.assertEqual(t.archetype_id, "a")
        self.assertAlmostEqual(t.coverage, 1.0)
        self.assertTrue(t.trusted)

    def test_prior_does_not_decide_the_truth(self) -> None:
        """先验 99:1，但牌全指向 b —— 真值必须是 b。

        这正是旧实现做不到的：它把 `log(prior)` 加进后验，先验越强越难被推翻。
        """
        a, b = self.meta.get("a"), self.meta.get("b")
        a.prior, b.prior = 0.99, 0.01
        try:
            t = self.p.retrospect("MAGE", self.b_ids)
        finally:
            a.prior, b.prior = 0.5, 0.5
        self.assertEqual(t.archetype_id, "b")

    def test_split_evidence_is_not_trusted(self) -> None:
        t = self.p.retrospect("MAGE", self.a_ids[:2] + self.b_ids[:2])
        self.assertFalse(t.trusted, "两套牌各占一半，标签本身就是猜的")

    def test_unrecognised_cards_are_reported_not_penalised(self) -> None:
        """谁都不认识的牌（偷来的牌）不该拉低所有原型的覆盖率。

        幸运币/衍生物在 retrospect 里已按 is_token 滤掉，不再进 seen；
        这里用一个真正陌生的牌验证「不认识也不罚」。
        """
        t = self.p.retrospect("MAGE", self.a_ids + ["STEAL_001"])
        self.assertAlmostEqual(t.coverage, 1.0)
        self.assertIn("STEAL_001", t.unexplained)

    def test_copies_are_capped_by_template(self) -> None:
        """模板里只有 2 张，见到 3 张时第 3 张不能算「已解释」。"""
        t = self.p.retrospect("MAGE", [self.a_ids[0]] * 3)
        self.assertEqual(t.explained, 2)
        self.assertLessEqual(t.coverage, 1.0)

    def test_oversized_template_cannot_win(self) -> None:
        """声明 50 张的模板靠「牌多」就能解释一切，不该参与比较。"""
        pool = [c.id for c in self.db.standard_pool("MAGE")]
        big = meta.Archetype(id="bloat", name="法师·巨型", card_class="MAGE",
                             prior=1.0, cards={c: 2 for c in pool[:21]})
        self.assertGreater(big.total(), meta.DECK_MAX_CARDS)
        t = infer.DeckPredictor(meta.MetaDB([big]), self.db).retrospect("MAGE", pool[:5])
        self.assertEqual(t.archetype_id, "")

    def test_schema2_list_revealed_is_accepted(self) -> None:
        """schema 2 的 revealed 是 [[id, 回合]]，从 json 读出来是 list 不是 tuple。

        只判 tuple 会把 list 当成 card_id 塞进 Counter，抛 unhashable。
        """
        rows = [{"opp_class": "WARRIOR",
                 "revealed": [[cid, 2] for cid in self.a_ids]} for _ in range(6)]
        revealed = json.loads(json.dumps(rows[0]["revealed"]))
        t = self.p.retrospect("MAGE", revealed)
        self.assertEqual(t.archetype_id, "a")
        self.assertTrue(t.trusted)


class TokenInRevealedTest(unittest.TestCase):
    """衍生物不是「对手打出的牌」。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.text = FIXTURE.read_text(encoding="utf-8")

    def _play(self, st, card_id: str, eid: int) -> None:
        # 调用约定：e.zone 已经是新区域，prev 传旧区域（见 _apply_tags）
        e = state.Entity(id=eid, card_id=card_id, controller=st.opp_id,
                         zone=state.ZONE_PLAY)
        st.entities[e.id] = e
        st._on_zone_change(e, state.ZONE_HAND, state.ZONE_PLAY)

    def test_summoned_token_is_not_recorded(self) -> None:
        st = state.replay_log_text(self.text, self.db)
        self.assertTrue(self.db.is_token("ICC_026t"), "骷髅是召唤出来的衍生物")
        self._play(st, "ICC_026t", 9001)
        self.assertNotIn("ICC_026t", st.revealed_opp_order)

    def test_real_card_is_still_recorded(self) -> None:
        st = state.replay_log_text(self.text, self.db)
        # 挑一张「有中文名、不是衍生物、fixture 里还没出现过」的真牌
        cid = next(c.id for c in self.db.standard_pool("WARRIOR")
                   if c.name and not self.db.is_token(c.id)
                   and c.id not in st.revealed_opp_order)
        self._play(st, cid, 9002)
        self.assertIn(cid, st.revealed_opp_order)


class ContentIdTest(unittest.TestCase):
    """盒子 id 由内容算，跟增删顺序无关。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()
        cls.deck = [c.id for c in cls.db.standard_pool("WARRIOR")][:6]

    def test_different_decks_get_different_ids(self) -> None:
        a = meta.content_id("WARRIOR", {self.deck[0]: 2})
        b = meta.content_id("WARRIOR", {self.deck[1]: 2})
        self.assertNotEqual(a, b)

    def test_id_ignores_dict_order(self) -> None:
        a = meta.content_id("WARRIOR", {self.deck[0]: 2, self.deck[1]: 1})
        b = meta.content_id("WARRIOR", {self.deck[1]: 1, self.deck[0]: 2})
        self.assertEqual(a, b, "同一套牌，插入顺序不同不能算出两个 id")


if __name__ == "__main__":
    unittest.main()
