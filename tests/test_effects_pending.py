"""认不出的牌：攒成待补清单、能被命令行导出、能从复盘窗一键交给 DSH。

设计约束来自 AGENTS.md：运行时不得自动改 data/effects.json。所以这条链路
到「把清单和 prompt 准备好」为止，改规则仍由人确认。
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai import cards, dsh_bridge, effects_pending


def _card(cid: str, name: str, **kw) -> cards.Card:
    return cards.Card(id=cid, name=name, **kw)


class PendingRecordTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.mkdtemp(prefix="_test-pending-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
        self.path = Path(tmp) / "effects_pending.jsonl"
        self.db = cards.CardDB([
            _card("T_ONE", "神秘法术", cost=3, type="SPELL", text="造成$3点伤害。"),
            _card("T_TWO", "神秘随从", cost=5, type="MINION", atk=4, health=5),
        ])

    def test_first_time_records_name_and_card_text(self) -> None:
        fresh = effects_pending.append_pending(["神秘法术"], self.db, self.path)
        self.assertEqual(fresh, ["神秘法术"])
        rows = effects_pending.load_pending(self.path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "T_ONE")
        self.assertEqual(rows[0]["cost"], 3)
        self.assertEqual(rows[0]["type"], "SPELL")
        self.assertIn("造成", rows[0]["text"])
        self.assertTrue(rows[0]["first_seen"])

    def test_same_card_is_not_recorded_twice(self) -> None:
        effects_pending.append_pending(["神秘法术"], self.db, self.path)
        fresh = effects_pending.append_pending(["神秘法术"], self.db, self.path)
        self.assertEqual(fresh, [])
        self.assertEqual(len(effects_pending.load_pending(self.path)), 1)

    def test_new_card_is_appended_next_to_old(self) -> None:
        effects_pending.append_pending(["神秘法术"], self.db, self.path)
        fresh = effects_pending.append_pending(["神秘随从"], self.db, self.path)
        self.assertEqual(fresh, ["神秘随从"])
        names = [r["name"] for r in effects_pending.load_pending(self.path)]
        self.assertEqual(names, ["神秘法术", "神秘随从"])

    def test_unknown_name_is_kept_without_faking_card_data(self) -> None:
        effects_pending.append_pending(["查无此牌"], self.db, self.path)
        row = effects_pending.load_pending(self.path)[0]
        self.assertEqual(row["id"], "")
        self.assertIsNone(row["cost"])
        self.assertEqual(row["text"], "")

    def test_missing_file_reads_as_empty(self) -> None:
        self.assertEqual(effects_pending.load_pending(self.path), [])

    def test_broken_line_is_skipped(self) -> None:
        self.path.write_text('{"name": "好牌"}\nnot json\n\n', encoding="utf-8")
        self.assertEqual([r["name"] for r in effects_pending.load_pending(self.path)], ["好牌"])

    def test_prune_drops_rows_that_now_parse(self) -> None:
        """已能解析的牌（造成3点伤害）在 prune=True 时从清单里清掉。"""
        self.path.write_text(
            json.dumps({"name": "神秘法术", "id": "T_ONE", "cost": 3,
                        "type": "SPELL", "text": "造成$3点伤害。"}, ensure_ascii=False) + "\n"
            + json.dumps({"name": "未知牌", "id": "T_X", "cost": 1,
                          "type": "SPELL", "text": "随机迫使一个友方随从攻击该随从"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rows = effects_pending.load_pending(self.path, prune=True, cards_db=self.db)
        self.assertEqual([r["name"] for r in rows], ["未知牌"])
        # 文件本身也被精简了
        rows2 = effects_pending.load_pending(self.path)
        self.assertEqual([r["name"] for r in rows2], ["未知牌"])

    def test_prune_write_uses_tmp_then_replace(self) -> None:
        """写回走临时文件 + os.replace：半截写入会丢掉整份待补清单。"""
        self.path.write_text(
            json.dumps({"name": "神秘法术", "id": "T_ONE", "cost": 3,
                        "type": "SPELL", "text": "造成$3点伤害。"}, ensure_ascii=False) + "\n"
            + json.dumps({"name": "未知牌", "id": "T_X", "cost": 1,
                          "type": "SPELL", "text": "随机迫使一个友方随从攻击该随从"},
                         ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        effects_pending.load_pending(self.path, prune=True, cards_db=self.db)
        self.assertEqual([p.name for p in self.path.parent.iterdir() if p.name.endswith(".tmp")],
                         [], "临时文件必须被 os.replace 挪走")
        self.assertEqual([r["name"] for r in effects_pending.load_pending(self.path)], ["未知牌"])

    def test_prune_keeps_rows_for_cards_not_in_db(self) -> None:
        """卡牌库查不到、又没存 text 的行不该被悄悄删掉。"""
        self.path.write_text(
            json.dumps({"name": "查无此牌", "id": "T_NOT_IN_DB", "cost": None,
                        "type": "", "text": ""}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rows = effects_pending.load_pending(self.path, prune=True, cards_db=self.db)
        self.assertEqual([r["name"] for r in rows], ["查无此牌"])

    def test_prune_resolves_rows_by_name_after_db_refresh(self) -> None:
        """卡牌进库前写的行 id 是空的，库更新后按 name 回查也要能清掉。"""
        self.path.write_text(
            json.dumps({"name": "T_ONE", "id": "", "cost": None,
                        "type": "", "text": ""}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rows = effects_pending.load_pending(self.path, prune=True, cards_db=self.db)
        self.assertEqual(rows, [])

    def test_prune_drops_enchantment_rows(self) -> None:
        """附魔实体不是打出的牌，不该留在待补清单。"""
        db = cards.CardDB([
            _card("T_ENC", "某附魔", type="ENCHANTMENT", text="法力值消耗减少。"),
        ])
        self.path.write_text(
            json.dumps({"name": "某附魔", "id": "T_ENC", "cost": 0,
                        "type": "ENCHANTMENT", "text": "法力值消耗减少。"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rows = effects_pending.load_pending(self.path, prune=True, cards_db=db)
        self.assertEqual(rows, [])

    def test_prune_repairs_mojibake_rows_by_id(self) -> None:
        """乱码行（UTF-8 被按 GBK 解过）有 id 就按卡库真文本重判，别一直留在清单里。"""
        self.path.write_text(json.dumps({
            "name": "鍔犻€熷厜鐜", "id": "END_011", "cost": 2, "type": "SPELL",
            "card_class": "NEUTRAL", "text": "鍦ㄤ綘鐨勫洖鍚堝紑濮嬫椂",
        }, ensure_ascii=False) + "\n", encoding="utf-8")
        db = cards.load()
        rows = effects_pending.load_pending(self.path, prune=True, cards_db=db)
        self.assertEqual(rows, [])
        self.assertEqual(self.path.read_text(encoding="utf-8"), "")

    def test_prune_off_keeps_everything(self) -> None:
        """默认 prune=False 不动清单，保持原行为。"""
        self.path.write_text(
            json.dumps({"name": "神秘法术", "id": "T_ONE", "cost": 3,
                        "type": "SPELL", "text": "造成$3点伤害。"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        rows = effects_pending.load_pending(self.path)
        self.assertEqual([r["name"] for r in rows], ["神秘法术"])


class PendingPromptTest(unittest.TestCase):
    def test_prompt_carries_names_ids_and_card_text(self) -> None:
        prompt = effects_pending.build_prompt([
            {"name": "神秘法术", "id": "T_ONE", "cost": 3, "type": "SPELL", "text": "造成$3点伤害。"},
        ])
        self.assertIn("神秘法术", prompt)
        self.assertIn("T_ONE", prompt)
        self.assertIn("造成$3点伤害。", prompt)
        self.assertNotIn("这个仓库是", prompt)
        self.assertNotIn("unittest", prompt)

    def test_prompt_looks_up_card_text_when_row_lacks_it(self) -> None:
        from hsai import cards
        db = cards.load()
        if db.get("MEND_505t2") is None:
            self.skipTest("本地卡库缺少 MEND_505t2")
        prompt = effects_pending.build_prompt([{"id": "MEND_505t2", "name": "MEND_505t2"}], db)
        self.assertIn("导通", prompt)
        self.assertIn("魔网", prompt)

    def test_empty_prompt_says_nothing_to_do(self) -> None:
        self.assertIn("没有待补", effects_pending.build_prompt([]))


class CliPendingTest(unittest.TestCase):
    def test_cards_pending_prints_rows(self) -> None:
        from hsai import cli
        tmp = tempfile.mkdtemp(prefix="_test-cli-pending-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
        path = Path(tmp) / "effects_pending.jsonl"
        path.write_text(json.dumps({"name": "神秘法术", "id": "T_ONE", "cost": 3,
                                    "type": "SPELL", "text": "造成$3点伤害。"},
                                   ensure_ascii=False) + "\n", encoding="utf-8")
        with mock.patch.object(effects_pending, "PENDING_PATH", path), \
                mock.patch.object(effects_pending, "_row_is_known", return_value=False), \
                mock.patch("sys.stdout", new_callable=lambda: __import__("io").StringIO()) as out:
            rc = cli.main(["cards", "--pending"])
        self.assertEqual(rc, 0)
        self.assertIn("神秘法术", out.getvalue())

    def test_cards_pending_says_clear_when_empty(self) -> None:
        from hsai import cli
        tmp = tempfile.mkdtemp(prefix="_test-cli-pending-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
        with mock.patch.object(effects_pending, "PENDING_PATH", Path(tmp) / "none.jsonl"), \
                mock.patch("sys.stdout", new_callable=lambda: __import__("io").StringIO()) as out:
            rc = cli.main(["cards", "--pending"])
        self.assertEqual(rc, 0)
        self.assertIn("没有待补", out.getvalue())


class DshBridgeTest(unittest.TestCase):
    def test_missing_cli_is_reported_not_raised(self) -> None:
        with mock.patch.object(dsh_bridge, "cli_path", return_value=None):
            ok, msg = dsh_bridge.launch()
        self.assertFalse(ok)
        self.assertIn("dsh", msg)

    def test_existing_server_just_opens_browser(self) -> None:
        with mock.patch.object(dsh_bridge, "cli_path", return_value=Path("dsh")), \
                mock.patch.object(dsh_bridge, "_port_free", return_value=False), \
                mock.patch.object(dsh_bridge.webbrowser, "open") as opened:
            ok, msg = dsh_bridge.launch(1234)
        self.assertTrue(ok)
        opened.assert_called_once()
        self.assertIn("1234", msg)

    def test_launch_with_prompt_writes_bridge_file(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="_test-bridge-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
        request_file = tmp / "hsai-bridge-request.json"
        with mock.patch.object(dsh_bridge, "REQUEST_FILE", request_file), \
                mock.patch.object(dsh_bridge, "cli_path", return_value=Path("dsh")), \
                mock.patch.object(dsh_bridge, "_port_free", return_value=False), \
                mock.patch.object(dsh_bridge.webbrowser, "open"):
            ok, msg = dsh_bridge.launch(1234, prompt="神秘法术待补", workspace_path=str(tmp))
        self.assertTrue(ok)
        self.assertTrue(request_file.exists())
        data = json.loads(request_file.read_text(encoding="utf-8"))
        self.assertEqual(data["prompt"], "神秘法术待补")
        self.assertEqual(data["path"], str(tmp))
        self.assertTrue(data["id"])
        self.assertIn("已交给 DSH", msg)

    def test_queue_request_failure_is_tolerated(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="_test-bridge-fail-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
        blocker = tmp / "parent-is-a-file"
        blocker.write_text("", encoding="utf-8")
        with mock.patch.object(dsh_bridge, "REQUEST_FILE", blocker / "x" / "f.json"):
            self.assertFalse(dsh_bridge.queue_request("x", "y"))

    def test_open_when_ready_prefers_token_url_from_stdout(self) -> None:
        class _Stdout:
            def __iter__(self):
                return iter(["dsh: loading plugins\n",
                             "dsh web: http://127.0.0.1:5577/?token=abc123\n"])

            def close(self) -> None:
                pass

        class _Proc:
            stdout = _Stdout()

        with mock.patch.object(dsh_bridge.webbrowser, "open") as opened:
            dsh_bridge._open_when_ready(_Proc(), "http://127.0.0.1:5577/")
        opened.assert_called_once_with("http://127.0.0.1:5577/?token=abc123")

    def test_open_when_ready_falls_back_to_plain_url(self) -> None:
        class _Stdout:
            def __iter__(self):
                return iter(["dsh: loading plugins\n"])

            def close(self) -> None:
                pass

        class _Proc:
            stdout = _Stdout()

        with mock.patch.object(dsh_bridge.webbrowser, "open") as opened:
            dsh_bridge._open_when_ready(_Proc(), "http://127.0.0.1:5577/")
        opened.assert_called_once_with("http://127.0.0.1:5577/")


if __name__ == "__main__":
    unittest.main()
