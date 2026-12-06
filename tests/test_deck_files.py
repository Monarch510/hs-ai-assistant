"""卡组一文件一卡组：读写、同步、迁移、自动匹配的回归用例。"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from hsai import advisor, cards as cards_mod, cli_deck, decks, state
from hsai.advisor import Advisor

FIXTURE = Path(__file__).parent / "fixtures" / "sample_game.log"


class DeckFilesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = cards_mod.load()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="hsai-deck-files-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.decks_dir = self.root / "decks"
        self.legacy = self.root / "our_deck.json"
        for p in (
            mock.patch.object(decks, "DECKS_DIR", self.decks_dir),
            mock.patch.object(decks, "OUR_DECK_JSON", self.legacy),
            mock.patch.object(decks, "load_queued", return_value=[]),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _deck(self, name: str, cid: str, *, source: str = "mine", **kw) -> decks.SavedDeck:
        return decks.SavedDeck(
            deck_id=(("mine_" if source == "mine" else "log_") + name), code="",
            name=name, class_en="MAGE", cards={cid: 2}, source=source, **kw)

    def test_write_deck_roundtrip(self) -> None:
        plan = {"key": ["K"]}
        deck = self._deck("甲", "C1", summary="快攻", plan=plan, tags=["快攻"], archetype="奥秘法")
        path = decks.write_deck(deck, self.decks_dir)
        self.assertTrue(path.name.startswith("mine_"), path.name)
        got = decks.load_dir(self.decks_dir)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].size, 2)
        self.assertEqual(got[0].class_cn, "法师")
        self.assertEqual(got[0].summary, "快攻")
        self.assertEqual(got[0].plan, plan)
        self.assertEqual(got[0].tags, ["快攻"])
        self.assertEqual(got[0].archetype, "奥秘法")

    def test_mine_deck_reuses_id_and_keeps_plan(self) -> None:
        first = decks.mine_deck(
            self.db, name="甲", class_en="MAGE", counts={"C1": 2},
            code="AAEC", tags=["快攻"])
        with first.open("a", encoding="utf-8") as fh:
            pass
        data = json.loads(first.read_text(encoding="utf-8"))
        data["plan"] = {"key": ["K"]}
        data["summary"] = "手写的"
        first.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        again = decks.mine_deck(
            self.db, name="甲", class_en="MAGE", counts={"C2": 3})
        self.assertEqual(again, first, "同名要原地更新，不能多出第二个文件")
        got = json.loads(again.read_text(encoding="utf-8"))
        self.assertEqual(got["cards"], ["C2", "C2", "C2"])
        self.assertEqual(got["plan"], {"key": ["K"]})
        self.assertEqual(got["summary"], "手写的")
        self.assertEqual(got["tags"], ["快攻"])

    def test_load_all_dedupes_prefers_mine(self) -> None:
        cid = "C1"
        # 名字不同但牌表相同：按「职业 + 牌表」归成一套，手写的概要胜出
        decks.write_deck(self._deck("我写的甲", cid, summary="我写的"), self.decks_dir)
        decks.write_deck(self._deck("日志的甲", cid, source="log", summary="日志的"),
                         self.decks_dir)
        got = decks.load_all(self.db, self.decks_dir)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].source, "mine")
        self.assertEqual(got[0].summary, "我写的")
        # 老单文件还在时也能读，同牌表让手写的胜出
        self.legacy.write_text(json.dumps({
            "name": "老卡组", "class": "法师", "cards": [cid, cid],
            "summary": "老的",
        }, ensure_ascii=False), encoding="utf-8")
        got = decks.load_all(self.db, self.decks_dir)
        self.assertEqual(len(got), 1, "老文件和新文件牌表相同，只留一份")
        self.assertEqual(got[0].source, "mine")
        self.assertEqual(got[0].summary, "我写的")
        # 同名不管 source：write_deck 已经归并成一个文件，身份跟第一次写的一致
        path = decks.write_deck(self._deck("同一套", cid, source="mine"), self.decks_dir)
        again = decks.write_deck(self._deck("同一套", cid, source="log", summary="后来"),
                                 self.decks_dir)
        self.assertEqual(again, path, "同名不新增文件")
        self.assertEqual(path.stem, "mine_同一套")

    def _fake_log(self, pairs: list[tuple[str, str]]) -> None:
        lines: list[str] = []
        for i, (name, deck_id) in enumerate(pairs):
            lines += [
                f"I 13:14:0{i}.6737988 ### {name}",
                f"I 13:14:0{i}.6737988 # Deck ID: {deck_id}",
                f"I 13:14:0{i}.6737988 AAEC{deck_id}BBBBBBBBBBBBB",
            ]
        (self.root / "Decks.log").write_text("\n".join(lines), encoding="utf-8")

    def _resolved(self, name: str, counts: dict) -> types.SimpleNamespace:
        return types.SimpleNamespace(
            name=name, card_class="MAGE", size=30, cards=[], counts=counts, unknown=[])

    def test_sync_writes_log_decks_and_skips_unchanged(self) -> None:
        self._fake_log([("快攻法", "111"), ("控制法", "222")])
        with mock.patch.object(decks, "find_decks_log", return_value=self.root / "Decks.log"), \
                mock.patch.object(decks.deckcode, "decode", return_value=object()), \
                mock.patch.object(decks.deckcode, "resolve", side_effect=[
                    self._resolved("快攻法", {"C1": 2}),
                    self._resolved("控制法", {"C2": 2}),
                ]):
            written = decks.sync(self.db, self.decks_dir)
        self.assertEqual(written, 2)
        paths = sorted(self.decks_dir.glob("*.json"))
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(p.name.startswith("log_") for p in paths))
        # 同内容再同步一次：零写入，文件 mtime 也不动
        before = [p.stat().st_mtime_ns for p in paths]
        with mock.patch.object(decks, "find_decks_log", return_value=self.root / "Decks.log"), \
                mock.patch.object(decks.deckcode, "decode", return_value=object()), \
                mock.patch.object(decks.deckcode, "resolve", side_effect=[
                    self._resolved("快攻法", {"C1": 2}),
                    self._resolved("控制法", {"C2": 2}),
                ]):
            self.assertEqual(decks.sync(self.db, self.decks_dir), 0)
        self.assertEqual([p.stat().st_mtime_ns for p in sorted(self.decks_dir.glob("*.json"))],
                         before)
        # 手录卡组的同名 log 牌表变了：只换牌表，不动文件身份和手写字段
        mine = self._deck("快攻法", "C1", summary="手写概要", source="mine")
        mine_path = decks.write_deck(mine, self.decks_dir)
        target_id = mine_path.stem
        with mock.patch.object(decks, "find_decks_log", return_value=self.root / "Decks.log"), \
                mock.patch.object(decks.deckcode, "decode", return_value=object()), \
                mock.patch.object(decks.deckcode, "resolve", return_value=self._resolved(
                    "快攻法", {"C3": 2})):
            decks.sync(self.db, self.decks_dir)
        self.assertEqual(len(list(self.decks_dir.glob("*.json"))), 2, "同名不新增文件")
        got = next(d for d in decks.load_dir(self.decks_dir) if d.name == "快攻法")
        self.assertEqual(got.deck_id, target_id)
        self.assertEqual(got.summary, "手写概要")
        self.assertEqual(dict(got.cards), {"C3": 2})
        # 手写的另一套牌不受同步影响
        own = self._deck("我的快攻", "C9", summary="别动我", source="mine")
        own_path = decks.write_deck(own, self.decks_dir)
        with mock.patch.object(decks, "find_decks_log", return_value=self.root / "Decks.log"), \
                mock.patch.object(decks.deckcode, "decode", return_value=object()), \
                mock.patch.object(decks.deckcode, "resolve", side_effect=[
                    self._resolved("快攻法", {"C3": 2}),
                    self._resolved("控制法", {"C2": 2}),
                ]):
            decks.sync(self.db, self.decks_dir)
        self.assertEqual(json.loads(own_path.read_text(encoding="utf-8"))["summary"], "别动我")

    def test_migrate_legacy(self) -> None:
        self.legacy.write_text(json.dumps({
            "name": "老卡组", "class": "牧师", "cards": ["C1", "C1"],
            "summary": "老的", "plan": {"key": ["K"]},
        }, ensure_ascii=False), encoding="utf-8")
        path = decks.migrate_legacy(self.decks_dir)
        self.assertIsNotNone(path)
        self.assertTrue(path.name.startswith("mine_"))
        self.assertTrue(self.legacy.with_suffix(".json.migrated").exists())
        got = decks.load_dir(self.decks_dir)[0]
        self.assertEqual(got.source, "mine")
        self.assertEqual(got.summary, "老的")
        self.assertEqual(got.plan, {"key": ["K"]})
        self.assertIsNone(decks.migrate_legacy(self.decks_dir), "只迁一次")

    def test_bad_json_is_skipped_without_tmp(self) -> None:
        bad = self.decks_dir / "log_bad.json"
        self.decks_dir.mkdir(parents=True, exist_ok=True)
        bad.write_text("{oops", encoding="utf-8")
        good = self._deck("甲", "C1")
        decks.write_deck(good, self.decks_dir)
        got = decks.load_dir(self.decks_dir)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].name, "甲")
        self.assertEqual(list(self.decks_dir.glob("*.tmp")), [])

    def test_advisor_auto_match(self) -> None:
        text = "\n".join(FIXTURE.read_text(encoding="utf-8").splitlines()[:40])
        ids = [c.id for c in list(self.db.by_id.values())[:3]]
        # 两套 log：开局前不该选中（只有一套 mine 时才会立刻认）
        one = self._deck("甲", ids[0], summary="概要甲", source="log")
        two = self._deck("乙", ids[1], summary="概要乙", source="log")
        decks.write_deck(one, self.decks_dir)
        decks.write_deck(two, self.decks_dir)

        adv = Advisor(self.db, meta_path=self.root / "meta")
        self.assertIsNone(adv._auto_deck, "两套牌不该在开局前就选中")

        st = state.replay_log_text(text, self.db)
        st._create_ts = "game-1"
        with mock.patch.object(decks, "load_queued", return_value=[two]):
            snap = adv.snapshot(st)
        self.assertEqual(adv.our_deck_name, "乙")
        self.assertEqual(adv.our_deck, [ids[1]] * 2)
        self.assertEqual(st.deck_size, 2)
        self.assertEqual(snap["deck"]["name"], "乙")
        self.assertEqual(snap["deck"]["source"], "log")
        self.assertEqual(adv.deck_summary, "概要乙")

        # 只留一套 mine：初始化时就认出来，不用等 queued / best_match
        for p in self.decks_dir.glob("*.json"):
            p.unlink()
        decks.write_deck(decks.replace(one, source="mine"), self.decks_dir)
        self.assertEqual(len(decks.load_dir(self.decks_dir)), 1)
        adv2 = Advisor(self.db, meta_path=self.root / "meta2")
        self.assertEqual(adv2.our_deck_name, "甲")
        self.assertIsNotNone(adv2._auto_deck)

    def test_preselected_mine_is_replaced_by_queued(self) -> None:
        # 只有一套 mine 时先预选显示，但局首 queued 必须能顶掉它
        ids = [c.id for c in list(self.db.by_id.values())[:4]]
        mine = self._deck("预选法师", ids[0], source="mine")
        decks.write_deck(mine, self.decks_dir)
        queued = decks.SavedDeck(
            deck_id="log_999", code="", name="牧师Queued", class_en="PRIEST",
            cards={ids[1]: 3}, source="log")

        adv = Advisor(self.db, meta_path=self.root / "meta-preselect")
        self.assertEqual(adv.our_deck_name, "预选法师")
        self.assertTrue(adv._deck_preselected)

        text = "\n".join(FIXTURE.read_text(encoding="utf-8").splitlines()[:40])
        st = state.replay_log_text(text, self.db)
        st._create_ts = "preselect-game"
        ours, opp = st.sides()
        ours.class_en = "PRIEST"
        with mock.patch.object(decks, "load_queued", return_value=[queued]), \
                mock.patch.object(st, "sides", return_value=(ours, opp)):
            snap = adv.snapshot(st)
        self.assertEqual(adv.our_deck_name, "牧师Queued")
        self.assertEqual(snap["deck"]["name"], "牧师Queued")
        self.assertFalse(adv._deck_preselected)

    def test_cli_list_and_show(self) -> None:
        cid = "C1"
        decks.write_deck(self._deck("甲", cid), self.decks_dir)
        with mock.patch.object(cli_deck, "_db", return_value=self.db), \
                mock.patch.object(decks, "load", return_value=[]):
            args = argparse.Namespace(action="list", code="", name="", file="")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_deck.cmd_deck(args)
            self.assertEqual(rc, 0)
            self.assertIn("甲", buf.getvalue())
            self.assertIn("mine", buf.getvalue())
            args = argparse.Namespace(action="show", code="甲", name="", file="")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_deck.cmd_deck(args)
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["name"], "甲")
        self.assertEqual(data["cards"], [cid, cid])


if __name__ == "__main__":
    unittest.main()
