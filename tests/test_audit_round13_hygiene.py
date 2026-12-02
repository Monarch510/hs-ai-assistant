"""数据与卫生审计修复 S8/S11/N1/N3：先写复现用例，再改代码。"""

from __future__ import annotations

import ast
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hsai import powerlog
from hsai.learn_weights import save_weights
from hsai.ui import Overlay
from hsai.ui_widgets import Widgets


class WeightsAtomicWriteTest(unittest.TestCase):
    def test_save_weights_preserves_user_note_and_other_keys(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "weights.json"
            path.write_text(
                json.dumps({"weights": {"a": 1}, "note": "我手写的说明", "custom": 42},
                           ensure_ascii=False),
                encoding="utf-8",
            )
            save_weights({"a": 9}, path=path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["weights"], {"a": 9})
            self.assertEqual(payload["note"], "我手写的说明")
            self.assertEqual(payload["custom"], 42)

    def test_failed_replace_keeps_old_file_intact(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "weights.json"
            old = '{"weights": {"a": 1}, "note": "old"}'
            path.write_text(old, encoding="utf-8")
            # os.replace 在 learn_weights 模块里引用，patch 那个模块
            with mock.patch("hsai.learn_weights.os.replace", side_effect=OSError("boom")):
                with self.assertRaises(OSError):
                    save_weights({"a": 9}, path=path)
            self.assertEqual(path.read_text(encoding="utf-8"), old)


class NestedEntityRefTest(unittest.TestCase):
    def test_block_start_nested_target_ref(self) -> None:
        body = (
            "BlockType=ATTACK Entity=[entityName=英雄 id=10 zone=PLAY player=1] "
            "EffectCardId=System.Collections.Generic.List`1[System.String] EffectIndex=-1 "
            "Target=[entityName=UNKNOWN ENTITY [cardType=INVALID] id=71 zone=PLAY "
            "zonePos=0 cardId= player=2] SubOption=-1"
        )
        ev = powerlog._parse_block_start(body, "00:00")
        self.assertEqual(ev.data.get("target_ref", {}).get("id"), 71)

    def test_choices_nested_source_ref(self) -> None:
        body = (
            "id=5 Player=测试玩家 ChoiceType=GENERAL Count=3 "
            "Source=[entityName=UNKNOWN ENTITY [cardType=INVALID] id=33 zone=PLAY "
            "zonePos=0 cardId=CS2_231 player=1]"
        )
        ev = powerlog._parse_choices(body, "00:00")
        self.assertEqual(ev.data.get("source", {}).get("id"), 33)


class _GeomHarness(Widgets):
    """只带 _apply_geometry/_fit_pane 需要的最小状态，避免真 Tk 布局噪音。"""

    def __init__(self, screen: tuple[int, int] = (1920, 1080)) -> None:
        self.root = mock.Mock()
        self.root.winfo_screenwidth.return_value = screen[0]
        self.root.winfo_screenheight.return_value = screen[1]
        self.panel = mock.Mock()
        self.panel.winfo_reqheight.return_value = 200
        self.width = 260
        self.deck_width = 190
        self.pos = [5000, 3000]
        self.collapsed = False
        self._panes = {"deck": {"win": mock.Mock(), "pos": [5000, 3000]}}
        win = self._panes["deck"]["win"]
        win.winfo_screenwidth.return_value = screen[0]
        win.winfo_screenheight.return_value = screen[1]
        win.winfo_reqheight.return_value = 200
        self._last_root_geom = None
        self._last_pane_geom = None


class WindowClampTest(unittest.TestCase):
    def test_root_x_clamped_inside_screen(self) -> None:
        h = _GeomHarness()
        h._apply_geometry()
        self.assertLessEqual(h._last_root_geom[2], 1920 - 60)

    def test_deck_pane_x_clamped_inside_screen(self) -> None:
        h = _GeomHarness()
        Overlay._fit_pane(h, "deck")
        self.assertLessEqual(h._last_pane_geom[2], 1920 - 60)


class TagFixtureHygieneTest(unittest.TestCase):
    def test_no_duplicate_literal_keys(self) -> None:
        path = Path(__file__).with_name("test_tag_rules.py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        dups: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            seen: set[str] = set()
            for key in node.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    if key.value in seen:
                        dups.append(key.value)
                    seen.add(key.value)
        self.assertEqual(dups, [])


if __name__ == "__main__":
    unittest.main()
