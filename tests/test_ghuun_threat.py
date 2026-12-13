"""对手戈霍恩的偷血威胁：按对手已打出的鲜血符文加成来提示。"""

from __future__ import annotations

import unittest

from hsai import cards as cards_mod
from hsai import state
from hsai.advisor import Advisor
from hsai.infer import Prediction
from hsai.state import Entity


class GhuunThreatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def _adv(self) -> Advisor:
        adv = Advisor.__new__(Advisor)
        adv.cards = self.db
        return adv

    def _state(self, opp_class: str, our_hp: int) -> state.GameState:
        st = state.GameState(self.db)
        st.our_id, st.opp_id = 1, 2
        hero = {"DEATHKNIGHT": "HERO_11", "MAGE": "HERO_08"}[opp_class]
        st._hero_entities = {1: 20, 2: 21}
        st.entities[20] = Entity(20, card_id="HERO_08", controller=1,
                                 zone=state.ZONE_PLAY, tags={"HEALTH": our_hp})
        st.entities[21] = Entity(21, card_id=hero, controller=2,
                                 zone=state.ZONE_PLAY, tags={"HEALTH": 30})
        return st

    def _defense(self, st: state.GameState, remaining: dict | None = None) -> list[str]:
        snap = {"our": {"board": []}, "opp": {"max_mana": 8}}
        pred = Prediction(remaining=remaining or {})
        return self._adv()._defense(st, pred, snap)

    def test_dk_two_blood_runes_warns(self) -> None:
        st = self._state("DEATHKNIGHT", 5)
        st.opp_runes_played["blood"] = 2
        lines = self._defense(st, {"BE_287": 0.5})
        self.assertTrue(any("防戈霍恩" in line and "偷 8 点" in line for line in lines), lines)

    def test_dk_ghuun_exhausted_no_warning(self) -> None:
        st = self._state("DEATHKNIGHT", 5)
        st.opp_runes_played["blood"] = 2
        self.assertFalse(any("防戈霍恩" in line for line in self._defense(st)))

    def test_dk_no_runes_healthy_hero_no_warning(self) -> None:
        st = self._state("DEATHKNIGHT", 30)
        self.assertFalse(any("防戈霍恩" in line for line in self._defense(st)))

    def test_non_dk_no_warning(self) -> None:
        st = self._state("MAGE", 5)
        st.opp_runes_played["blood"] = 2
        self.assertFalse(any("防戈霍恩" in line for line in self._defense(st)))


if __name__ == "__main__":
    unittest.main()
