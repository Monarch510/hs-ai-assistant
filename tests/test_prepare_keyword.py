"""预备关键词：只有自带「预备」的牌能从手牌拖到牌库换减费。

「使其获得预备」是把预备给别人（通缉海报），自己不能预备。
"""

from __future__ import annotations

import unittest

from hsai.cards import Card, CardDB
from hsai.model import Board, SideState
from hsai.policy_actions import legal_actions


def _board(hand: list[Card]) -> Board:
    me = SideState(mana=6)
    me.hand = list(hand)
    foe = SideState()
    return Board([me, foe], 5, 0, cards=CardDB([]))


class PrepareKeywordTest(unittest.TestCase):
    def test_grant_prepare_spell_is_not_offered_as_prepare(self) -> None:
        # 通缉海报：发现一张 5 费以上随从使其获得预备；自己没有预备
        cap = Card(id="CAP_407", name="通缉海报", cost=2, type="SPELL",
                   text="<b>发现</b>一张法力值消耗大于或等于（5）点的随从牌，使其获得<b>预备</b>。")
        acts = legal_actions(_board([cap]), 0, CardDB([]))
        self.assertFalse([a for a in acts if a.kind == "prepare"])

    def test_self_prepare_minion_is_offered(self) -> None:
        card = Card(id="JAIL_321", name="机灵的即兴舞者", cost=3, type="MINION",
                    atk=3, health=3, text="<b>预备</b>。<b>战吼：</b>随机施放两个法师奥秘。")
        acts = legal_actions(_board([card]), 0, CardDB([]))
        self.assertTrue([a for a in acts if a.kind == "prepare"])

    def test_conditional_self_prepare_is_offered(self) -> None:
        # 狱中老鸟：预备是条件触发，但仍是自己带预备
        card = Card(id="JAIL_453", name="狱中老鸟", cost=5, type="MINION",
                    atk=4, health=6, text="嘲讽。当你在本牌在你手中时预备，本牌的法力值消耗也会等量减少。")
        acts = legal_actions(_board([card]), 0, CardDB([]))
        self.assertTrue([a for a in acts if a.kind == "prepare"])


if __name__ == "__main__":
    unittest.main()
