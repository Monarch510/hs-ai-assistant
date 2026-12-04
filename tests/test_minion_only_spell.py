"""写明「对一个随从造成N点」的法术只能打随从，不能当直伤打脸。"""

import unittest

from hsai.cards import CardDB, load
from hsai.model import Effect, Board, can_hit_face, parse_effect
from hsai.model_units import SideState, Unit
from hsai.policy_actions import legal_actions
from hsai.policy_lethal import max_face_damage


def _board(me: SideState, foe: SideState):
    return Board([me, foe], 5, 0, cards=CardDB([]))


class MinionOnlyParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load()

    def _eff(self, cid):
        return parse_effect(self.db.get(cid))

    def test_minion_target_spells_are_minion_only(self):
        for cid in ("END_025", "BE_284", "AT_001", "AT_004"):
            with self.subTest(cid=cid):
                self.assertTrue(self._eff(cid).minion_only, cid)

    def test_face_eligible_spells_are_not_minion_only(self):
        for cid in ("CS2_024", "DS1_185"):
            with self.subTest(cid=cid):
                self.assertFalse(self._eff(cid).minion_only, cid)

    def test_can_hit_face_respects_minion_only(self):
        self.assertFalse(can_hit_face(Effect(damage=3, scope="target", minion_only=True)))
        self.assertTrue(can_hit_face(Effect(damage=3, scope="target")))
        self.assertTrue(can_hit_face(Effect(damage=3, scope="enemy_hero")))


class MinionOnlyActionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load()

    def test_no_face_action_for_minion_only_spell(self):
        spell = self.db.get("END_025")
        me = SideState(mana=10, max_mana=10, hand=[spell])
        foe = SideState(hero_hp=30, board=[Unit(card_id="", name="随从", atk=2, hp=3)])
        acts = legal_actions(_board(me, foe), 0, self.db)
        faces = [a for a in acts if a.target == "enemy_hero"]
        self.assertEqual(faces, [])
        self.assertTrue(any(a.target == "enemy:0" for a in acts))

    def test_face_spell_still_gets_face_action(self):
        spell = self.db.get("DS1_185")
        me = SideState(mana=10, max_mana=10, hand=[spell])
        foe = SideState(hero_hp=30, board=[Unit(card_id="", name="随从", atk=2, hp=3)])
        acts = legal_actions(_board(me, foe), 0, self.db)
        self.assertTrue(any(a.target == "enemy_hero" for a in acts))

    def test_minion_only_spell_excluded_from_lethal_burst(self):
        spell = self.db.get("END_025")
        me = SideState(mana=10, max_mana=10, hand=[spell])
        foe = SideState(hero_hp=30, board=[])
        result = max_face_damage(_board(me, foe), 0, self.db)
        self.assertEqual(result["spell"], 0)


if __name__ == "__main__":
    unittest.main()
