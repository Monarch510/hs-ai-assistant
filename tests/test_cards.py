"""卡牌库 / 文本效果解析。"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from hsai import cards as cards_mod
from hsai.model import parse_effect


class CardDBTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def test_loaded(self) -> None:
        self.assertGreater(len(self.db), 1000, "卡牌库应有上千张牌（需要联网更新过一次）")

    def test_lookup_by_id_and_name(self) -> None:
        c = self.db.get("CS2_029")
        self.assertIsNotNone(c)
        self.assertEqual(c.name, "火球术")
        self.assertEqual(self.db.by_name_or_id("火球术").card_class, "MAGE")
        # case-insensitive
        self.assertIsNotNone(self.db.get("cs2_029"))

    def test_class_cn(self) -> None:
        self.assertEqual(self.db.get("CS2_029").class_cn, "法师")

    def test_unknown(self) -> None:
        self.assertIsNone(self.db.get("NOT_A_CARD"))
        self.assertEqual(self.db.display_name("NOT_A_CARD"), "NOT_A_CARD")


class EffectParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def test_damage(self) -> None:
        eff = parse_effect(self.db.get("CORE_CS2_029"))
        self.assertEqual(eff.damage, 6)
        self.assertFalse(eff.aoe)

    def test_aoe(self) -> None:
        eff = parse_effect(self.db.get("CORE_CS2_032"))
        self.assertEqual(eff.damage, 5)
        self.assertTrue(eff.aoe)
        self.assertEqual(eff.scope, "enemy_minions")

    def test_freeze(self) -> None:
        eff = parse_effect(self.db.get("CORE_CS2_024"))
        self.assertEqual(eff.damage, 3)
        self.assertTrue(eff.freeze)

    def test_draw(self) -> None:
        eff = parse_effect(self.db.get("CORE_CS2_023"))  # 奥术智慧：抽两张
        self.assertEqual(eff.draw, 2)

    def test_minion_without_text_is_known(self) -> None:
        eff = parse_effect(self.db.get("CORE_CS2_182"))  # 冰风雪人，无效果
        self.assertTrue(eff.known)
        self.assertTrue(eff.is_empty())


class CardLoadBadRowTest(unittest.TestCase):
    """卡牌库缓存里混进坏行时：跳过它，别让整个程序起不来。"""

    def setUp(self) -> None:
        tmp = tempfile.mkdtemp(prefix="_test-cards-badrow-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.cache = Path(tmp) / "cards_zhCN.json"

    def _load_rows(self, rows):
        self.cache.write_text(json.dumps({"rows": rows}, ensure_ascii=False), encoding="utf-8")
        out = io.StringIO()
        with mock.patch.object(cards_mod, "cache_path", return_value=self.cache), \
                redirect_stdout(out):
            return cards_mod.load(auto_update=False), out.getvalue()

    def test_bad_rows_skipped_good_rows_kept(self) -> None:
        good1 = cards_mod._to_row(cards_mod.Card(id="CS2_029", name="火球术", cost=4))
        good2 = cards_mod._to_row(cards_mod.Card(id="CS2_023", name="奥术智慧", cost=3))
        short = ["CS2_030"]                      # 缺 name → Card(**d) TypeError
        not_a_row = 7                            # 不是序列 → zip(_FIELDS, 7) TypeError
        bad_mech = list(good2)
        bad_mech[12] = 7                         # mechanics 不是序列 → tuple(7) TypeError
        db, out = self._load_rows([good1, short, not_a_row, bad_mech, good2])
        self.assertEqual(len(db), 2, "两张好牌必须都在")
        self.assertIsNotNone(db.get("CS2_029"))
        self.assertIsNotNone(db.get("CS2_023"))
        self.assertIn("[warn]", out)
        self.assertIn("3 行", out)

    def test_all_bad_rows_give_empty_db_not_crash(self) -> None:
        db, out = self._load_rows([[7], None, ["CS2_029"]])
        self.assertEqual(len(db), 0)
        self.assertIn("3 行", out)


if __name__ == "__main__":
    unittest.main()
