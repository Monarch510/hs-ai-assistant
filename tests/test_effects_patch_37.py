"""公正审判：奥秘触发式效果，占位为 none，不误伤主动版 1/1。"""

import unittest

from hsai import cards
from hsai.model_effects import parse_effect


class JudgementPlaceholderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards.load()

    def test_wc_033(self) -> None:
        card = self.db.get("WC_033")
        if card is None:
            self.skipTest("卡库里没有 WC_033")
        eff = parse_effect(card)
        self.assertTrue(eff.known)
        self.assertEqual(eff.scope, "none")

    def test_synthetic_secret_wording(self) -> None:
        eff = parse_effect(cards.Card("T_JUDGE", "测试审判", 1, "PALADIN", "SPELL",
                                      text="当一个敌方随从攻击时，将其攻击力和生命值变为1"))
        self.assertEqual(eff.scope, "none")

    def test_active_version_not_matched(self) -> None:
        eff = parse_effect(cards.Card("T_JUDGE2", "主动版", 1, "PALADIN", "SPELL",
                                      text="使一个敌方随从的攻击力和生命值变为1。"))
        self.assertNotEqual(eff.scope, "none")


if __name__ == "__main__":
    unittest.main()
