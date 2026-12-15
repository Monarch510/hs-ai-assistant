"""`board_from_state` 的口径：武器只建一次、攻击次数不落武器池。

对应 00-现状 §5.14 / §6：同一函数里换个行号重写同一个字段，
前一段白写；`x or 默认值` 会把疲劳期的 0 张当成「没数据」。
"""

from __future__ import annotations

import unittest

from hsai import cards
from hsai.advisor import board_from_state
from hsai.state import ZONE_PLAY, Entity, GameState


def _state_with_weapon(durability: int = 3) -> GameState:
    st = GameState(cards.load())
    st.turn = 3
    st.turn_owner = 1
    st.our_id, st.opp_id = 1, 2
    st.player_ids = {1: 10}
    st.entities[10] = Entity(10, tags={"PLAYER_ID": 1, "HERO_ENTITY": 20})
    st.entities[20] = Entity(20, card_id="HERO_01", controller=1, zone=ZONE_PLAY,
                             tags={"ATK": 3, "HEALTH": 30})
    st.entities[30] = Entity(30, card_id="CS2_106", controller=1, zone=ZONE_PLAY,
                             tags={"ATK": 3, "DURABILITY": durability})
    return st


class WeaponTest(unittest.TestCase):
    def test_weapon_keeps_durability(self) -> None:
        b = board_from_state(_state_with_weapon(3))
        self.assertIsNotNone(b.sides[0].weapon)
        self.assertEqual(b.sides[0].weapon.hp, 3)       # 修复前被第二次构造写成 1
        self.assertEqual(b.sides[0].weapon.max_hp, 3)

    def test_weapon_is_built_once(self) -> None:
        """武器只建一次、攻击次数只落英雄计数器。

        原来靠数源码里 `me.weapon = Unit(` 和 `weapon_attacks_left = ` 的出现次数 ——
        换个行号重写一遍就守不住。改成看构造结果：再建一遍会把耐久盖成 1、
        两个攻击计数器都置位会让 apply_action 多打一次。
        """
        side = board_from_state(_state_with_weapon(3)).sides[0]
        self.assertEqual((side.weapon.hp, side.weapon.max_hp), (3, 3))
        self.assertEqual(side.weapon_attacks_left, 0,
                         "攻击次数不允许写进武器池")
        self.assertEqual(side.hero_attacks_left, 1,
                         "次数要落在英雄计数器上")




if __name__ == "__main__":
    unittest.main()
