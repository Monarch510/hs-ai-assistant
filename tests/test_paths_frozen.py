"""冻结后 ROOT 必须指向 exe 同目录，而不是 python 解释器或 _MEIPASS。

data 下所有路径都相对 ROOT 推导，ROOT 错了整个程序读写全错位，
而且不会报错 —— 所以这里钉死两种 ROOT 的取法。
"""

from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path

import hsai.paths as paths_mod


class FrozenRootTest(unittest.TestCase):
    def test_non_frozen_root_unchanged(self) -> None:
        """非冻结时 ROOT 仍是项目根（hsai/ 的上一级），保持原行为。"""
        expected = Path(paths_mod.__file__).resolve().parent.parent
        self.assertEqual(paths_mod.ROOT, expected)
        self.assertEqual(paths_mod.DATA_DIR, expected / "data")

    def test_frozen_root_points_to_executable_dir(self) -> None:
        """冻结后 ROOT 用 sys.executable 的目录，data 子路径不变。"""
        had_frozen = hasattr(sys, "frozen")
        old_frozen = getattr(sys, "frozen", None)
        old_executable = sys.executable
        fake_exe = Path("D:/apps/炉石传说AI助手/hsai.exe")
        try:
            sys.frozen = True
            sys.executable = str(fake_exe)
            reloaded = importlib.reload(paths_mod)
            self.assertEqual(reloaded.ROOT, fake_exe.resolve().parent)
            self.assertEqual(reloaded.DATA_DIR, fake_exe.resolve().parent / "data")
            self.assertEqual(reloaded.EFFECTS_JSON.name, "effects.json")
        finally:
            if had_frozen:
                sys.frozen = old_frozen
            else:
                del sys.frozen
            sys.executable = old_executable
            importlib.reload(paths_mod)

    def test_frozen_flag_false_uses_module_dir(self) -> None:
        """frozen 为假（即使设了 executable）仍用原逻辑，不被误判成冻结。"""
        had_frozen = hasattr(sys, "frozen")
        old_frozen = getattr(sys, "frozen", None)
        old_executable = sys.executable
        try:
            sys.frozen = False
            sys.executable = "D:/apps/other/hsai.exe"
            reloaded = importlib.reload(paths_mod)
            expected = Path(reloaded.__file__).resolve().parent.parent
            self.assertEqual(reloaded.ROOT, expected)
        finally:
            if had_frozen:
                sys.frozen = old_frozen
            else:
                del sys.frozen
            sys.executable = old_executable
            importlib.reload(paths_mod)


if __name__ == "__main__":
    unittest.main()
