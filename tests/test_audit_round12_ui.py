"""第八轮审计修复（批4 UI 层）：M9 签名、M8 复盘、S2 空牌库、S3 顺序、S4 快照。

先写复现用例，再改代码。tkinter 替身与写盘改道复用 tests/_ui_support.py。
"""

from __future__ import annotations

import copy
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests._ui_support import prepare, widget_texts

prepare()

import hsai.ui as ui_mod                        # noqa: E402
import hsai.ui_ai as ui_ai_mod                  # noqa: E402
from hsai.ui import Overlay                     # noqa: E402
from hsai import ai as ai_mod                   # noqa: E402
from hsai import cards, memory, policy as policy_mod  # noqa: E402
from hsai.state import GameState                # noqa: E402


def _snap(**kw) -> dict:
    s = {
        "phase": "playing", "turn": 5, "is_our_turn": True, "turn_known": True,
        "end_turn_seq": 0, "turn_ending": False,
        "prediction": {"name": "快攻猎", "confidence": 0.8},
        "advice": {"lines": [{"title": "打脸"}], "lethal": False},
        "warning": "", "mulligan": {"advice": []},
        "our": {
            "class_cn": "法师", "health": 30, "armor": 0, "hand_count": 4,
            "deck_count": 25, "mana": 5,
            "hand": [{"id": "A"}], "board": [{"id": "M", "atk": 2, "hp": 3}],
            "weapon": {"atk": 0, "durability": 0},
            "secrets": [], "quests": [], "ongoing": [],
        },
        "opp": {
            "class_cn": "猎人", "health": 28, "armor": 0, "hand_count": 3,
            "board": [], "secrets": [], "quests": [], "ongoing": [],
        },
        "deck": {"left": 25, "cards": [{"id": "A", "count": 1}]},
        "review": [], "choice": {"options": []},
        "cthun": {"count": 4, "total": 10},
        "passive": {"name": "", "played": 2, "every": 5},
    }
    s.update(kw)
    return s


class _OverlayCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="hsai-r12-ui-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patches = [
            mock.patch.object(ui_mod, "STATE_PATH", self.root / "window.json"),
            mock.patch.object(ui_mod, "DATA_DIR", self.root),
            mock.patch.object(ui_mod, "LAST_REVIEW_JSON", self.root / "last_review.json"),
            mock.patch.object(ui_mod, "ADVICE_LOG_JSONL", self.root / "advice.jsonl"),
            mock.patch.object(ui_mod.logutil, "log"),
            mock.patch.object(ai_mod, "is_ready", return_value=False),
        ]
        for p in patches:
            p.start()
        self.addCleanup(lambda: [q.stop() for q in patches])
        self.db = cards.CardDB([])
        self.st = GameState(self.db)
        self.ov = Overlay(self.db, demo=True)
        self.ov._tick = lambda: None
        # 不 stub _maybe_ai/_update：下面有测试直接调它们验证真实逻辑
        self.ov._sync_bar = lambda *a, **k: None
        self.ov._render_collapsed = lambda *a, **k: None
        self.addCleanup(lambda: self.ov.quit())


# ① M9：签名必须覆盖「渲染真的读的字段」，但别把不渲染的抖动塞回去
class SignatureCompletenessTest(_OverlayCase):
    def _changed(self, mutate) -> bool:
        base = self.ov._signature(_snap())
        snap = _snap()
        mutate(snap)
        return self.ov._signature(snap) != base

    def test_signature_tracks_rendered_hud_fields(self) -> None:
        # 血量/护甲/手牌/牌库/场攻/对手护甲都画在「对战信息」，变了必须重绘
        for path, value in [
            (("our", "health"), 19),
            (("our", "armor"), 5),
            (("our", "hand_count"), 1),
            (("our", "deck_count"), 20),
            (("opp", "armor"), 5),
            (("opp", "hand_count"), 2),
            (("turn_known",), False),
        ]:
            with self.subTest(path=path):
                def mutate(s, path=path, value=value):
                    d = s
                    for k in path[:-1]:
                        d = d[k]
                    d[path[-1]] = value
                self.assertTrue(self._changed(mutate), f"{path} 变化要触发重绘")

    def test_signature_tracks_board_atk_hp_and_weapon(self) -> None:
        def board_atk(s):
            s["our"]["board"][0]["atk"] = 4
        def board_hp(s):
            s["our"]["board"][0]["hp"] = 6
        def weapon(s):
            s["our"]["weapon"] = {"atk": 3, "durability": 2}
        for fn in (board_atk, board_hp, weapon):
            with self.subTest(fn=fn.__name__):
                self.assertTrue(self._changed(fn), f"{fn.__name__} 变化要触发重绘")

    def test_signature_tracks_choice_cthun_passive(self) -> None:
        def choice(s):
            s["choice"] = {"options": [{"name": "选我"}, {"name": "或我"}]}
        def cthun(s):
            s["cthun"] = {"count": 6, "total": 10}
        def passive(s):
            s["passive"]["played"] = 4
        for fn in (choice, cthun, passive):
            with self.subTest(fn=fn.__name__):
                self.assertTrue(self._changed(fn), f"{fn.__name__} 变化要触发重绘")

    def test_signature_ignores_unrendered_noise(self) -> None:
        # end_turn_seq / review / mana 只在 advice_log 与 AI prompt 里用，不直接渲染
        def end_seq(s):
            s["end_turn_seq"] = 99
        def review(s):
            s["review"] = ["有失误"]
        def mana(s):
            s["our"]["mana"] = 9
        for fn in (end_seq, review, mana):
            with self.subTest(fn=fn.__name__):
                self.assertFalse(self._changed(fn), f"{fn.__name__} 不该触发整窗重绘")

    def test_signature_keeps_deck_left(self) -> None:
        # 注意别误删：_deck_sig 读 deck.left 画进标题，变了必须重绘右窗
        def left(s):
            s["deck"]["left"] = 20
        self.assertTrue(self._changed(left), "deck.left 变化必须重绘右窗标题")


# ② M8：局末复盘不能把常驻「对战信息」destroy 掉
class ReviewPreservesBattleBoxTest(_OverlayCase):
    def test_render_last_review_keeps_battle_box_alive(self) -> None:
        self.ov._collapsed.discard("对战信息")
        self.ov._render(_snap())
        box = self.ov._battle_box
        self.assertTrue(self.ov._widget_alive(box))
        self.ov._render_last_review()
        self.assertTrue(self.ov._widget_alive(box),
                        "复盘那几十秒里，常驻对战信息不能消失")


# ③ S2：牌库抽空后右窗不要塌成一片空白
class EmptyDeckTest(_OverlayCase):
    def test_empty_deck_still_shows_section_and_placeholder(self) -> None:
        self.ov._collapsed.discard("牌库剩余")
        snap = _snap()
        snap["deck"] = {"left": 0, "cards": []}
        self.ov._render(snap)
        texts = widget_texts(self.ov.root)
        self.assertTrue(any("牌库剩余" in t for t in texts), "空牌库也要画标题")
        self.assertTrue(any("牌库已空" in t for t in texts), "要给玩家一句说明，别留空窗")


# ④b 抉择走引擎打分时，要把「对手是否快攻」从 prediction 标签传进去
class ChoiceOppFastTest(_OverlayCase):
    def _choice_snap(self, tags):
        snap = _snap()
        snap["choice"] = {"type": "GENERAL",
                          "options": [{"name": "火球术"}, {"name": "寒冰箭"}]}
        snap["prediction"] = {"name": "快攻猎", "confidence": 0.8,
                              "candidates": [{"name": "快攻猎", "tags": tags}]}
        return snap

    def test_aggro_tags_set_opp_fast(self):
        snap = self._choice_snap(["快攻"])
        st = self.st
        board = mock.MagicMock()
        board.sides = [mock.MagicMock(mana=5)]
        with mock.patch.object(ai_mod, "is_ready", return_value=True), \
                mock.patch.object(ui_ai_mod, "board_from_state", return_value=board), \
                mock.patch.object(self.ov, "_note_soft_failure") as note, \
                mock.patch.object(policy_mod, "pick_choice") as pick:
            pick.return_value = (0, "可打", 1.0)
            self.ov._maybe_ai(snap, st)
        self.assertTrue(pick.call_args.kwargs.get("opp_fast"),
                        "快攻标签要转成 opp_fast=True 传进 pick_choice")

    def test_no_aggro_tags_leaves_opp_fast_false(self):
        snap = self._choice_snap(["控制"])
        st = self.st
        board = mock.MagicMock()
        board.sides = [mock.MagicMock(mana=5)]
        with mock.patch.object(ai_mod, "is_ready", return_value=True), \
                mock.patch.object(ui_ai_mod, "board_from_state", return_value=board), \
                mock.patch.object(self.ov, "_note_soft_failure") as note, \
                mock.patch.object(policy_mod, "pick_choice") as pick:
            pick.return_value = (0, "可打", 1.0)
            self.ov._maybe_ai(snap, st)
        self.assertFalse(pick.call_args.kwargs.get("opp_fast"),
                         "非快攻标签不该误传 opp_fast=True")



if __name__ == "__main__":
    unittest.main()
