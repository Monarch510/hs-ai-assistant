"""炉石盒子同步的单元测试：全部内联假数据，不联网、不碰真实 data/。"""

from __future__ import annotations

import argparse
import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from hsai import cards as cards_mod
from hsai import cli_meta, meta, meta_box
from hsai.meta_types import Archetype


def cli_namespace(**kw):
    defaults = dict(action="sync-box", days=7, per_class=5, mode="标准",
                    min_decks=5, keep=False)
    defaults.update(kw)
    return argparse.Namespace(**defaults)


def _30(cid="CS2_029", alt="EX1_169"):
    """测试用的 30 张卡表：主卡 29 张 + 副卡 1 张。"""
    return ",".join([f"{cid}:1"] * 29 + [f"{alt}:1"])


def _entry(job="06", liupai="德鲁伊-快攻", toPage=None,
           time="2026-12-06 20:00:00", mode="标准", **extra):
    toPage = toPage if toPage is not None else _30()
    d = {
        "cipher": "AAECA_" + job + liupai + toPage + time,
        "job": job, "time": time, "game_mode": mode, "deckString": {
            "liupai": liupai, "toPage": toPage,
        },
    }
    d.update(extra)
    return d


class _FakeDB:
    """只用于 parse_todeck/aggregate：CardDB.get 的极简替身。"""

    def __init__(self, ids=("CS2_029", "EX1_169", "CS2_023", "ETC_080", "CORE_REV_946")):
        self.by_id = {cid: type("C", (), {"id": cid, "name": cid, "cost": 1})()
                      for cid in ids}

    def get(self, cid):
        return self.by_id.get(str(cid).upper())


class PayloadTest(unittest.TestCase):
    def test_var_prefix_and_truncated_tail(self) -> None:
        good = _entry(title="完整")
        bad = _entry(title="被截断")
        text = ("var pm20835=[" + json.dumps(good, ensure_ascii=False) + ","
                + json.dumps(bad, ensure_ascii=False)[:60])  # 截断尾
        out = meta_box.parse_payload(text)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "完整")

    def test_bad_json_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            meta_box.parse_payload("var pm20835=[{bad json}]")

    def test_garbage_without_array(self) -> None:
        # 没有 [ 的分块是正常情况，不再抛 ValueError。
        self.assertEqual(meta_box.parse_payload("nothing here"), [])

    def test_chunk_without_array_head_returns_empty(self) -> None:
        # 分块整块不含 [（数组头不在这块里），只覆盖到对象字段：返回空。
        text = '2,CATA_155:1},{"cipher":"x","title":"残"'
        self.assertEqual(meta_box.parse_payload(text), [])

    def test_chunk_starting_mid_object(self) -> None:
        # 分块从对象中间开始：残尾 } 要跳过，后面的完整对象要收。
        full = json.dumps(_entry(title="完整"), ensure_ascii=False)
        self.assertEqual(meta_box.parse_payload(full[:20] + ",["), [])
        self.assertEqual([e["title"] for e in meta_box.parse_payload(
            '[{"junk":1},' + full)], ["完整"])
        self.assertEqual([e["title"] for e in meta_box.parse_payload(
            '[{"cipher":"x","title":"前"},' + full)], ["前", "完整"])

    def test_chunk_starting_mid_string(self) -> None:
        # 分块落在 JSON 字符串中间：串里的 `{...}` 不能被当成对象边界，
        # 否则扫描器错位，连后面的完整对象一起漏掉（真机上 16 块里有 15 块这样）。
        first = _entry(job="06", toPage="CS2_029:1,{junk}:1,EX1_169:1,[x]")
        second = _entry(job="08", title="完整")
        full = ("var pm20835=[" + json.dumps(first, ensure_ascii=False) + ","
                + json.dumps(second, ensure_ascii=False) + "]")
        cut = full.index("{junk}") + 1  # 切在字符串里，且开头不是 `{`/`[`/`var `
        chunk = full[cut:]
        self.assertEqual([e["title"] for e in meta_box.parse_payload(chunk)], ["完整"])


class ParseToDeckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _FakeDB()

    def test_real_box_entry_shape(self) -> None:
        # 真盒子条目的是顶层 {cipher, deckString{liupai,toPage}, time, ...}；
        # parse_payload 用 cipher 判定「真条目」，别把它当成假对象丢掉。
        entries, _ = meta_box.fetch_recent(
            datetime(2026, 12, 1), chunk=8, max_bytes=8,
            _fetch=lambda s, e, u: ("var pm20835=[" + json.dumps(_entry(), ensure_ascii=False)
                                     ).encode("utf-8"))
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["deckString"]["liupai"], "德鲁伊-快攻")

    def test_pipe_plus_comma_and_whitespace(self) -> None:
        counts, unknown = meta_box.parse_todeck(
            "CS2_029:2, EX1_169:1|ETC_080+CORE_REV_946:1", self.db)
        self.assertEqual(counts, Counter({"CS2_029": 2, "EX1_169": 1,
                                          "ETC_080": 1, "CORE_REV_946": 1}))
        self.assertFalse(unknown)

    def test_unknown_id_and_bad_token_do_not_raise(self) -> None:
        counts, unknown = meta_box.parse_todeck(
            "CS2_029:2,FAKE_999:1,TIME_001t1:2,BAD:x,CS2_023:0,:3,,", self.db)
        self.assertEqual(counts, Counter({"CS2_029": 2}))
        self.assertEqual(unknown, Counter({"FAKE_999": 1, "TIME_001t1": 1}))

    def test_empty_input(self) -> None:
        self.assertEqual(meta_box.parse_todeck("", self.db), (Counter(), Counter()))


class ClassMappingTest(unittest.TestCase):
    def test_liupai_prefix_preferred_over_job(self) -> None:
        self.assertEqual(meta_box._class_of(_entry(job="08", liupai="德鲁伊-快攻")), "DRUID")

    def test_job_fallback_and_rogue_alias(self) -> None:
        self.assertEqual(meta_box._class_of(_entry(job="03", liupai="节奏")), "ROGUE")
        self.assertEqual(meta_box._class_of(_entry(job="11", liupai="")), "DEATHKNIGHT")

    def test_unknown_class_returns_empty(self) -> None:
        self.assertEqual(meta_box._class_of(_entry(job="99", liupai="")), "")

    def test_style_strips_class_prefix(self) -> None:
        self.assertEqual(meta_box._style_of(_entry(liupai="牧师-其他")), "其他")
        self.assertEqual(meta_box._style_of(_entry(liupai="死亡骑士-其他")), "其他")
        self.assertEqual(meta_box._style_of(_entry(liupai="盗贼-快攻")), "快攻")
        self.assertEqual(meta_box._style_of(_entry(liupai="萨满-其他")), "其他")
        self.assertEqual(meta_box._style_of(_entry(liupai="任务牧")), "任务牧")
        self.assertEqual(meta_box._style_of(_entry(liupai="术士-")), "其他")
        self.assertEqual(meta_box._style_of(_entry(liupai="")), "其他")



def _five(job="06", liupai="德鲁伊-快攻", toPage=None,
          hours=range(5), mode="标准"):
    return [
        _entry(job=job, liupai=liupai, toPage=toPage, mode=mode,
               time=f"2026-12-0{6 - h // 24} {20 - h % 24:02d}:00:00")
        for h in hours
    ]


class AggregateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _FakeDB()

    def test_mode_time_min_decks_and_per_class(self) -> None:
        # 套数拉开档次：快攻 6 > 控制 5 > 中速 5，per_class=2 应取前两个。
        # 同类套数相同时按 liupai 字典序，「控制」排在「中速」前面。
        entries = (_five(liupai="德鲁伊-快攻") + _five(liupai="德鲁伊-控制")
                   + _five(liupai="德鲁伊-中速"))
        entries += _five(liupai="德鲁伊-快攻", hours=range(5, 6))  # 快攻 6 套
        entries += _five(liupai="德鲁伊-OTK", hours=range(4))  # 不足 min_decks
        entries += _five(liupai="法师-快攻", job="08", mode="狂野")  # 模式过滤
        entries += _five(liupai="法师-控制", job="08", hours=range(24, 29))  # 时间过滤
        cutoff = datetime(2026, 12, 6, 0, 0, 0)
        arts, report = meta_box.aggregate(entries, self.db, cutoff=cutoff,
                                          per_class=2, min_decks=5)
        druids = [a for a in arts if a.card_class == "DRUID"]
        self.assertEqual(len(druids), 2)
        self.assertEqual({a.name for a in druids}, {"快攻", "中速"})
        self.assertEqual(report["skipped_mode"], 5)
        self.assertEqual(report["skipped_time"], 5)
        self.assertEqual(report["skipped_size"], 0)
        self.assertEqual(report["skipped_small"], 4)
        self.assertEqual(report["kept"], 2)

    def test_half_decks_are_dropped(self) -> None:
        # toPage 只有 20 张（玩家上传的半套牌）必须整条丢弃，
        # 不能让它当代表性卡表；30/40 张的正常条目保留。
        half20 = ",".join(["CS2_029:1"] * 20)  # 正好 20 张
        half21 = ",".join(["EX1_169:1"] * 21)  # 21 张
        full30 = ",".join(["CS2_029:1"] * 30)  # 正好 30 张
        entries = _five(toPage=half20) + _five(toPage=half21) + _five(toPage=full30)
        arts, report = meta_box.aggregate(entries, self.db, min_decks=5)
        self.assertEqual(report["skipped_size"], 10)
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].cards, {"CS2_029": 30})
        self.assertEqual(report["classes"]["德鲁伊"]["total"], 5)

    def test_merge_class_prefix_style(self) -> None:
        # 「牧师-其他」和「其他」剥掉前缀后是同一流派，必须合并成一个桶。
        entries = (_five(job="09", liupai="牧师-其他")
                   + _five(job="09", liupai="其他"))
        arts, report = meta_box.aggregate(entries, self.db, min_decks=5)
        priests = [a for a in arts if a.card_class == "PRIEST"]
        self.assertEqual(len(priests), 1)
        self.assertEqual(priests[0].name, "其他")
        # 「其他」先验降权到原占比的 1/10，原占比留在 share 里
        self.assertAlmostEqual(priests[0].prior, 0.1)
        self.assertAlmostEqual(priests[0].prior_base, 0.1)
        self.assertAlmostEqual(priests[0].share, 1.0)
        self.assertEqual(report["classes"]["牧师"]["total"], 10)

    def test_tie_picks_most_recent_deck(self) -> None:
        old = _entry(toPage=_30("CS2_029", "CS2_029"), time="2026-12-01 10:00:00")
        new = _entry(toPage=_30("EX1_169", "EX1_169"), time="2026-12-06 21:00:00")
        # 两种卡表各两票，平手必须取 time 最近的那份卡表。
        arts, _ = meta_box.aggregate([old, new, dict(old), dict(new)],
                                     self.db, min_decks=4)
        winner = next(a for a in arts if a.card_class == "DRUID")
        self.assertEqual(winner.cards, {"EX1_169": 30})

    def test_prior_denominator_is_all_class_decks(self) -> None:
        # 快攻 15、控制 5，另加一个只有 4 套（< min_decks）的 OTK 流派。
        # prior 分母必须是该职业全部 24 套，不是进榜的 20 套 ——
        # 未进榜流派的占比就留在分母里，不硬塞给某个原型，prior_base 留档可核对。
        entries = (_five(liupai="德鲁伊-快攻") * 3 + _five(liupai="德鲁伊-控制")
                   + _five(liupai="德鲁伊-OTK", hours=range(4)))
        arts, report = meta_box.aggregate(entries, self.db, min_decks=5)
        druids = {a.name: a for a in arts if a.card_class == "DRUID"}
        self.assertEqual(set(druids), {"快攻", "控制"})
        for a in druids.values():
            self.assertEqual(a.prior, a.prior_base)
        self.assertAlmostEqual(druids["快攻"].prior, 15 / 24)
        self.assertAlmostEqual(druids["控制"].prior, 5 / 24)
        self.assertLess(sum(a.prior for a in druids.values()), 1.0)
        self.assertEqual(report["classes"]["德鲁伊"]["total"], 24)

    def test_unknown_cards_counted_not_dropped(self) -> None:
        # 30 张卡表里夹一张未知卡：卡库里没有的那张被跳过，整套仍保留。
        to_page = ",".join(["CS2_029:1"] * 29 + ["FAKE_999:1"])
        entries = _five(toPage=to_page)
        arts, report = meta_box.aggregate(entries, self.db, min_decks=5)
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].cards, {"CS2_029": 29})
        self.assertEqual(report["unknown"], Counter({"FAKE_999": 5}))
        self.assertEqual(report["unknown_total"], 5)
        self.assertEqual(report["unknown_decks"], 5)

    def test_other_style_prior_downweighted_and_share_kept(self) -> None:
        # 快攻 8、控制 1、「其他」1（共 10 套）：其他原占比 1/10，
        # 落盘 prior 应是它的 1/10；share 留原占比，其余原型不变。
        entries = (_five(liupai="德鲁伊-快攻", hours=range(8))
                   + _five(liupai="德鲁伊-控制", hours=range(1))
                   + _five(liupai="德鲁伊-其他", hours=range(1)))
        arts, _ = meta_box.aggregate(entries, self.db, per_class=3, min_decks=1)
        by_name = {a.name: a for a in arts if a.card_class == "DRUID"}
        self.assertEqual(set(by_name), {"快攻", "控制", "其他"})
        self.assertAlmostEqual(by_name["快攻"].prior, 8 / 10)
        self.assertAlmostEqual(by_name["控制"].prior, 1 / 10)
        self.assertAlmostEqual(by_name["其他"].share, 1 / 10)
        self.assertAlmostEqual(by_name["其他"].prior, 1 / 10 * 0.1)
        self.assertAlmostEqual(by_name["其他"].prior_base, 1 / 10 * 0.1)


class WriteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.meta = self.root / "meta"
        self.meta.mkdir()
        (self.meta / "learned_old.json").write_text("{}", encoding="utf-8")
        (self.meta / "deck_old.json").write_text("{}", encoding="utf-8")
        self.db = cards_mod.load()
        self.a = Archetype(id="box_标准_DRUID_abcd1234", name="德鲁伊-快攻",
                           card_class="DRUID", prior=1.0, prior_base=1.0,
                           cards={"CS2_029": 2}, source="box")

    def test_backup_moves_old_files_before_write(self) -> None:
        backup = meta_box.write_archetypes([self.a], self.meta, db=self.db, backup=True,
                                           now=datetime(2026, 12, 6, 22, 0, 0))
        self.assertIsNotNone(backup)
        self.assertTrue((backup / "learned_old.json").is_file())
        self.assertTrue((backup / "deck_old.json").is_file())
        self.assertFalse((self.meta / "learned_old.json").exists())
        names = sorted(p.name for p in self.meta.glob("*.json"))
        self.assertEqual(names, ["box_标准_DRUID_abcd1234.json"])
        payload = json.loads((self.meta / names[0]).read_text(encoding="utf-8"))
        self.assertEqual(payload["prior"], 1.0)
        self.assertEqual(payload["cards"][0]["name"], "火球术")

    def test_keep_does_not_remove_old_files(self) -> None:
        backup = meta_box.write_archetypes([self.a], self.meta, backup=False)
        self.assertIsNone(backup)
        names = sorted(p.name for p in self.meta.glob("*.json"))
        self.assertEqual(names, ["box_标准_DRUID_abcd1234.json",
                                 "deck_old.json", "learned_old.json"])


class DownweightRoundTripTest(unittest.TestCase):
    """降权后的 prior 经 MetaDB.load 重新归一，相对权重确实被压到约 1/10。"""

    def test_normalized_prior_of_other_is_about_one_tenth(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            meta_dir = Path(d) / "meta"
            meta_dir.mkdir()
            db = cards_mod.load()
            # 原占比 快攻 0.9 / 其他 0.1；其他落盘时 0.1 再 ×0.1 = 0.01。
            # 直接写 as_dict（跟 write_archetypes 一样），不经 MetaDB 构造的归一。
            arts = [
                Archetype(id="a", name="快攻", card_class="DRUID", prior=0.9,
                          prior_base=0.9, cards={"CS2_029": 30}, source="box", share=0.9),
                Archetype(id="b", name="其他", card_class="DRUID", prior=0.01,
                          prior_base=0.01, cards={"EX1_169": 30}, source="box", share=0.1),
            ]
            for a in arts:
                (meta_dir / f"{a.id}.json").write_text(
                    json.dumps(a.as_dict(db), ensure_ascii=False), encoding="utf-8")
            # 落盘值：其他前/后端都是 0.01，share 仍是原占比 0.1
            payload = json.loads((meta_dir / "b.json").read_text(encoding="utf-8"))
            self.assertAlmostEqual(payload["prior"], 0.01)
            self.assertAlmostEqual(payload["prior_base"], 0.01)
            self.assertAlmostEqual(payload["share"], 0.1)
            # 载入后归一：0.01 / (0.9 + 0.01) ≈ 0.011，远低于未降权时的 0.1
            loaded = meta.MetaDB.load(db, meta_dir)
            other = loaded.get("b")
            self.assertIsNotNone(other)
            self.assertAlmostEqual(other.prior, 0.01 / 0.91, places=4)
            self.assertLess(other.prior, 0.02)
            self.assertAlmostEqual(loaded.get("a").prior, 0.9 / 0.91, places=4)


class FetchTest(unittest.TestCase):
    def _entry_bytes(self, time, cipher):
        return (json.dumps(dict(_entry(time=time), cipher=cipher), ensure_ascii=False)
                + ",").encode("utf-8")

    def test_stops_when_oldest_before_cutoff(self) -> None:
        calls = []

        def fake_fetch(start, end, url):
            calls.append(start)
            if start == 0:
                return ("var pm20835=[").encode("utf-8") + \
                    self._entry_bytes("2026-12-06 20:00:00", "a") + \
                    self._entry_bytes("2026-12-04 20:00:00", "b")
            self.fail("最早 time 已早于 cutoff，不该再请求下一块")

        cutoff = datetime(2026, 12, 5, 0, 0, 0)
        entries, stats = meta_box.fetch_recent(
            cutoff, max_bytes=8 * 1024 * 1024, chunk=4 * 1024 * 1024, _fetch=fake_fetch)
        self.assertEqual(len(calls), 1)
        self.assertEqual(stats["entries"], 2)
        self.assertEqual(stats["oldest"], "2026-12-04 20:00:00")

    def test_keeps_going_while_within_window(self) -> None:
        calls = []
        chunk = 4 * 1024 * 1024
        payload = ("var pm20835=[").encode("utf-8") + \
            self._entry_bytes("2026-12-06 20:00:00", "a")
        full = payload + b" " * (chunk - len(payload))  # 填满一块，不触发「到尾」提前停

        def fake_fetch(start, end, url):
            calls.append(start)
            return full

        cutoff = datetime(2026, 12, 1, 0, 0, 0)
        meta_box.fetch_recent(cutoff, max_bytes=12 * 1024 * 1024,
                              chunk=chunk, _fetch=fake_fetch)
        self.assertEqual(calls, [0, chunk, 2 * chunk])

    def test_dedup_overlapping_boundary(self) -> None:
        chunk = 4 * 1024 * 1024
        a = self._entry_bytes("2026-12-06 20:00:00", "same")
        b = self._entry_bytes("2026-12-06 19:00:00", "other")

        def fake_fetch(start, end, url):
            if start == 0:
                return ("var pm20835=[").encode("utf-8") + a + b
            return a + b  # 下一块从对象中间开始，a 是跨块重复的

        entries, stats = meta_box.fetch_recent(
            datetime(2026, 12, 1), max_bytes=8 * 1024 * 1024,
            chunk=chunk, _fetch=fake_fetch)
        self.assertEqual(stats["entries"], 2)
        self.assertEqual(len(entries), 2)

    def test_chunk_without_array_does_not_break_fetch(self) -> None:
        # 一块没有 [（正常情况），下一块有完整对象：不抛，且能拿到对象。
        chunk = 4 * 1024 * 1024
        full = json.dumps(_entry(title="完整"), ensure_ascii=False)
        headless = '2,CATA_155:1},{"cipher":"x","title":"残"'.encode("utf-8")
        no_head = headless + b" " * (chunk - len(headless))  # 填满一块，不触发「到尾」提前停

        def fake_fetch(start, end, url):
            if start == 0:
                return no_head
            return ("var pm20835=[{" + full[1:] + "]").encode("utf-8")

        entries, stats = meta_box.fetch_recent(
            datetime(2026, 12, 1), max_bytes=8 * 1024 * 1024,
            chunk=chunk, _fetch=fake_fetch)
        self.assertEqual([e["title"] for e in entries], ["完整"])
        self.assertEqual(stats["entries"], 1)


class SyncFailureTest(unittest.TestCase):
    def test_network_failure_leaves_meta_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            meta_dir = Path(d) / "meta"
            meta_dir.mkdir()
            (meta_dir / "old.json").write_text("{}", encoding="utf-8")
            args = cli_namespace(days=3)
            with mock.patch.object(cli_meta.meta_box, "sync",
                                   side_effect=OSError("connection refused")), \
                 mock.patch.object(cli_meta, "META_DIR", meta_dir), \
                 redirect_stdout(io.StringIO()) as out:
                rc = cli_meta.cmd_meta(args)
            self.assertEqual(rc, 2)
            self.assertIn("同步失败，保留原库", out.getvalue())
            self.assertEqual(sorted(p.name for p in meta_dir.glob("*.json")), ["old.json"])


class SyncDryRunTest(unittest.TestCase):
    """sync-box --dry-run 必须真的不落盘：以前它照样写盘，还会备份并清空旧库。"""

    def _run(self, *, dry_run):
        with tempfile.TemporaryDirectory() as d:
            meta_dir = Path(d) / "meta"
            meta_dir.mkdir()
            old = meta_dir / "old.json"
            old.write_text("{}", encoding="utf-8")
            before = old.stat().st_mtime_ns
            dir_before = meta_dir.stat().st_mtime_ns
            base = datetime.now() - timedelta(hours=1)
            entries = [_entry(time=(base - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"))
                       for i in range(5)]
            stats = {"bytes": 0, "entries": len(entries), "chunks": 1,
                     "oldest": entries[-1]["time"], "newest": entries[0]["time"]}
            args = cli_namespace(dry_run=dry_run, days=3, min_decks=1)
            # sync 里的 META_DIR 是调用时才 import 的，两处都挡住，绝不能碰真实 data/meta
            with mock.patch.object(meta_box, "fetch_recent", return_value=(entries, stats)), \
                 mock.patch.object(cli_meta, "_db", return_value=_FakeDB()), \
                 mock.patch.object(cli_meta, "META_DIR", meta_dir), \
                 mock.patch("hsai.paths.META_DIR", meta_dir), \
                 redirect_stdout(io.StringIO()) as out:
                rc = cli_meta.cmd_meta(args)
            return (rc, out.getvalue(), sorted(p.name for p in meta_dir.glob("*.json")),
                    before, old.stat().st_mtime_ns if old.exists() else None,
                    dir_before, meta_dir.stat().st_mtime_ns)

    def test_dry_run_writes_nothing_and_leaves_mtime(self) -> None:
        rc, out, names, before, after, dir_before, dir_after = self._run(dry_run=True)
        self.assertEqual(rc, 0)
        self.assertEqual(names, ["old.json"])
        self.assertEqual(after, before, "dry-run 不该动到库文件")
        self.assertEqual(dir_after, dir_before, "dry-run 不该动到目录")
        self.assertIn("将写入", out)
        self.assertIn("--dry-run", out)

    def test_without_dry_run_still_writes_and_backs_up(self) -> None:
        rc, out, names, _, after, _, _ = self._run(dry_run=False)
        self.assertEqual(rc, 0)
        self.assertNotIn("old.json", names)
        self.assertEqual(len(names), 1)
        self.assertIsNone(after, "旧库应已被移进备份目录")
        self.assertIn("旧库已备份到", out)


if __name__ == "__main__":
    unittest.main()
