"""状态层审计修复 M1/M7/M5/S5/S6：先写复现用例，再改代码。

覆盖：认输/掉线结束对局、MAXRESOURCES 进白名单并被优先读取、
嘲讽/圣盾日志 tag 优先、先手按法力上限推断、疲劳值跨分支读取。
不读 data/：卡牌库在用例里现造，日志事件直接构造。
"""

from __future__ import annotations

import unittest

from hsai import powerlog as pl
from hsai import state
from hsai.cards import Card, CardDB
from hsai.state import Entity, GameState


class MaxResourcesTest(unittest.TestCase):
    """M7：MAXRESOURCES 必须进 tag 白名单，并作为法力上限的权威来源。"""

    def test_tag_key_accepts_maxresources(self):
        self.assertEqual(pl.tag_key("MAXRESOURCES"), "MAXRESOURCES")
        self.assertEqual(pl.tag_key("32"), "MAXRESOURCES")

    def test_maxresources_event_survives_parse(self):
        text = ("D 20:00:00.0000000 GameState.DebugPrintPower() - "
                "TAG_CHANGE Entity=10 tag=MAXRESOURCES value=15\n")
        events = pl.parse_text(text)
        self.assertTrue(any(e.data.get("tag") == "MAXRESOURCES" for e in events),
                        [e.data for e in events])

    def test_side_prefers_maxresources_over_remaining(self):
        st = GameState()
        st.turn = 7
        st.player_ids[1] = 10
        st.entities[10] = Entity(10, controller=1, tags={
            "PLAYER_ID": 1, "MAXRESOURCES": 10, "RESOURCES": 2, "RESOURCES_USED": 0,
        })
        s = st._side(1)
        self.assertEqual((s.mana, s.max_mana), (2, 10))


class PlayStateExitTest(unittest.TestCase):
    """M1：认输(7)/掉线(6) 也要结束对局；已实现的胜负(3/4) 不能回退。"""

    def _playstate(self, val: int, controller: int = 1) -> GameState:
        st = GameState()
        st.entities[10] = Entity(10, controller=controller)
        st.apply(pl.Event(kind="tag_change", data={
            "tag": "PLAYSTATE", "value": val, "entity": 10,
        }))
        return st

    def test_concede_ends_game_and_opponent_wins(self):
        st = self._playstate(7, controller=1)
        self.assertTrue(st.game_over)
        self.assertEqual(st.phase, "game_over")
        self.assertEqual(st.winner, 2)

    def test_disconnect_ends_game_without_winner(self):
        st = self._playstate(6, controller=1)
        self.assertTrue(st.game_over)
        self.assertEqual(st.phase, "game_over")
        self.assertIsNone(st.winner)

    def test_win_and_loss_still_bind_winner(self):
        self.assertEqual(self._playstate(4, controller=1).winner, 1)
        self.assertEqual(self._playstate(3, controller=1).winner, 2)


class DynamicTauntShieldTest(unittest.TestCase):
    """M5：日志 tag 是当时的真实状态，卡面只是静态兜底。"""

    def _state(self, mechanics: tuple[str, ...]) -> GameState:
        db = CardDB([Card(id="X", name="随从", type="MINION",
                          atk=2, health=3, mechanics=mechanics)])
        st = GameState(db)
        st.turn = 3
        st.entities[30] = Entity(30, card_id="X", controller=1, zone=state.ZONE_PLAY,
                                 tags={"ATK": 2, "HEALTH": 3})
        return st

    def test_granted_taunt_beats_empty_card_text(self):
        st = self._state(())
        st.entities[30].tags["TAUNT"] = 1
        self.assertTrue(st._card_view(st.entities[30])["taunt"])

    def test_silenced_taunt_is_removed(self):
        st = self._state(("TAUNT",))
        st.entities[30].tags["TAUNT"] = 0
        self.assertFalse(st._card_view(st.entities[30])["taunt"])

    def test_granted_divine_shield_beats_empty_card_text(self):
        st = self._state(())
        st.entities[30].tags["DIVINE_SHIELD"] = 1
        self.assertTrue(st._card_view(st.entities[30])["divine_shield"])

    def test_consumed_divine_shield_is_removed(self):
        st = self._state(("DIVINE_SHIELD",))
        st.entities[30].tags["DIVINE_SHIELD"] = 0
        self.assertFalse(st._card_view(st.entities[30])["divine_shield"])


class FirstPlayerByMaxManaTest(unittest.TestCase):
    """S5：先手靠法力上限判，不能因为花掉水晶就翻面。"""

    def _infer(self, maximum: int, remaining: int) -> GameState:
        st = GameState()
        st.our_id = 1
        st.turn = 5
        st.player_ids[1] = 10
        st.entities[10] = Entity(10, controller=1, tags={
            "PLAYER_ID": 1, "MAXRESOURCES": maximum, "RESOURCES": remaining,
        })
        st._infer_first_player()
        return st

    def test_remaining_mana_does_not_flip_first_player(self):
        for remaining in (0, 1, 2, 3):
            with self.subTest(remaining=remaining):
                self.assertEqual(self._infer(3, remaining).first_player, 1)

    def test_zero_remaining_mana_is_still_inferred(self):
        self.assertEqual(self._infer(3, 0).first_player, 1)

    def test_unknown_first_player_keeps_legacy_fallback(self):
        # 先手确实没确定时沿用既有回退，别让 S5 的收紧破坏回合推算契约
        st = GameState()
        st.first_player = None
        st.turn = 5
        self.assertEqual(st._mana_from_turn(1), (3, 3))
        self.assertEqual(st._mana_from_turn(2), (2, 2))


class FatigueReadTest(unittest.TestCase):
    """S6：疲劳与读到没读到 RESOURCES 无关，且要进快照。"""

    def test_fatigue_without_resources_reaches_side(self):
        st = GameState()
        st.turn = 3
        st.player_ids[1] = 10
        st.entities[10] = Entity(10, controller=1, tags={
            "PLAYER_ID": 1, "FATIGUE": 3,
        })
        s = st._side(1)
        self.assertEqual(s.fatigue, 3)
        self.assertEqual(s.as_dict()["fatigue"], 3)

    def test_fatigue_with_resources_reaches_side(self):
        st = GameState()
        st.turn = 3
        st.player_ids[1] = 10
        st.entities[10] = Entity(10, controller=1, tags={
            "PLAYER_ID": 1, "RESOURCES": 2, "FATIGUE": 1,
        })
        s = st._side(1)
        self.assertEqual(s.fatigue, 1)


if __name__ == "__main__":
    unittest.main()
