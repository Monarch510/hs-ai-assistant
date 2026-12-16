"""日志位置发现 + log.config 写入。

这一块是为真实环境写的：炉石的日志目录不止一个位置，而且会按会话分子目录。
测试用临时目录模拟三种布局，确保 find_power_log 都能认出来。

注意：测试一律传 include_ambient=False，否则会读到本机真实安装目录，
结果依赖「跑测试的这台机器装没装炉石」——那种测试没有意义。
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

from hsai import logwatch


def _session_log(root: Path, name: str) -> Path:
    logs = root / "Logs" / name
    logs.mkdir(parents=True, exist_ok=True)
    p = logs / "Power.log"
    p.write_text("D 00:00:00.0 GameState.DebugPrintPower() - CREATE_GAME\n", encoding="utf-8")
    return p


def _only_this(p: Path) -> Path | None:
    return logwatch.find_power_log([p], include_ambient=False)


class FindLogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="hsai_logs_"))

    def test_flat_layout(self) -> None:
        logs = self.tmp / "Logs"
        logs.mkdir()
        (logs / "Power.log").write_text("D 00:00:00.0 GameState.DebugPrintPower() - CREATE_GAME\n",
                                        encoding="utf-8")
        found = _only_this(self.tmp)
        self.assertIsNotNone(found)
        self.assertEqual(found, logs / "Power.log")

    def test_session_subdir_layout(self) -> None:
        """实测遇到过的布局：Logs\\Hearthstone_2026_10_31_12_09_15\\Power.log"""
        old = _session_log(self.tmp, "Hearthstone_2026_10_30_20_37_45")
        new = _session_log(self.tmp, "Hearthstone_2026_10_31_12_09_15")
        old_time = time.time() - 3600
        os.utime(old, (old_time, old_time))
        self.assertEqual(_only_this(self.tmp), new, "应该选最新的那一份")

    def test_nothing_found(self) -> None:
        self.assertIsNone(_only_this(self.tmp))

    def test_root_level_power_log(self) -> None:
        p = self.tmp / "Power.log"
        p.write_text("", encoding="utf-8")
        self.assertEqual(_only_this(self.tmp), p)

    def test_numbered_power_log(self) -> None:
        p = self.tmp / "Logs" / "Power_1.log"
        p.parent.mkdir(parents=True)
        p.write_text("x", encoding="utf-8")
        self.assertEqual(_only_this(self.tmp), p)


class SetupLogConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="hsai_hs_"))
        (self.tmp / "Hearthstone.exe").write_text("", encoding="utf-8")

    def _setup(self, **kw):
        kw.setdefault("include_ambient", False)
        return logwatch.setup_log_config([self.tmp], **kw)

    def test_creates_config(self) -> None:
        results = self._setup()
        target = self.tmp / "log.config"
        self.assertTrue(target.exists())
        text = target.read_text(encoding="utf-8")
        self.assertIn("[Power]", text)
        self.assertIn("LogLevel=1", text)
        self.assertTrue(any("已创建" in msg for _, msg in results))

    def test_idempotent(self) -> None:
        self._setup()
        results = self._setup()
        self.assertTrue(any("已开启" in msg for _, msg in results), results)

    def test_backs_up_foreign_config(self) -> None:
        target = self.tmp / "log.config"
        target.write_text("[Other]\nLogLevel=2\n", encoding="utf-8")
        results = self._setup()
        self.assertTrue((self.tmp / "log.config.bak").exists(), "覆盖前必须备份")
        self.assertIn("[Power]", target.read_text(encoding="utf-8"))
        self.assertTrue(any("备份" in msg for _, msg in results))

    def test_empty_backup_is_rewritten(self) -> None:
        """空 .bak 等于没备份（上次可能写坏了）：再覆盖时必须重写它。"""
        target = self.tmp / "log.config"
        old = "[Other]\nLogLevel=2\n"
        target.write_text(old, encoding="utf-8")
        backup = self.tmp / "log.config.bak"
        backup.write_text("", encoding="utf-8")
        self._setup()
        self.assertEqual(backup.read_text(encoding="utf-8"), old)
        self.assertEqual(target.read_text(encoding="utf-8"), logwatch.LOG_CONFIG_BODY)

    def test_dry_run_writes_nothing(self) -> None:
        self._setup(dry_run=True)
        self.assertFalse((self.tmp / "log.config").exists())

    def test_write_is_atomic_and_backup_is_complete(self) -> None:
        target = self.tmp / "log.config"
        old = "[Other]\nLogLevel=2\n"
        target.write_text(old, encoding="utf-8")
        self._setup()
        self.assertEqual(target.read_text(encoding="utf-8"), logwatch.LOG_CONFIG_BODY)
        self.assertEqual((self.tmp / "log.config.bak").read_text(encoding="utf-8"), old)
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.endswith(".tmp")], [],
                         "临时文件必须被 os.replace 挪走，不能留在炉石目录里")

    def test_dry_run_leaves_existing_config_and_backup_alone(self) -> None:
        target = self.tmp / "log.config"
        old = "[Other]\nLogLevel=2\n"
        target.write_text(old, encoding="utf-8")
        self._setup(dry_run=True)
        self.assertEqual(target.read_text(encoding="utf-8"), old)
        self.assertFalse((self.tmp / "log.config.bak").exists())
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.endswith(".tmp")], [])

    def test_ignores_non_hearthstone_dir(self) -> None:
        empty = Path(tempfile.mkdtemp(prefix="hsai_empty_"))
        targets = logwatch.log_config_targets([empty], include_ambient=False)
        self.assertNotIn(empty, targets)
        self.assertEqual(targets, [])

    def test_targets_require_exe_or_data_dir(self) -> None:
        no_exe = Path(tempfile.mkdtemp(prefix="hsai_noexe_"))
        (no_exe / "Hearthstone_Data").mkdir()
        self.assertIn(no_exe, logwatch.log_config_targets([no_exe], include_ambient=False))


class RememberInstallDirTest(unittest.TestCase):
    """ambient 分支会缓存「从运行中的进程找到的安装目录」。

    这条路径以前从没被覆盖过：其他用例一律 include_ambient=False，而
    remember_install_dir 只在 ambient 分支里调用 —— 于是它里面漏掉 DATA_DIR
    导入、直接 NameError，一直没人发现。实际后果是「开着炉石启动悬浮窗就崩」。
    """

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="hsai_inst_"))
        self._old_cache = logwatch.INSTALL_CACHE
        self._old_proc = logwatch._proc_cache
        logwatch.INSTALL_CACHE = self.tmp / "install_dir.txt"
        # 塞进进程缓存，省掉一次 PowerShell 探测
        logwatch._proc_cache = (time.time(), self.tmp)

    def tearDown(self) -> None:
        logwatch.INSTALL_CACHE = self._old_cache
        logwatch._proc_cache = self._old_proc

    def test_ambient_roots_cache_install_dir(self) -> None:
        roots = logwatch.candidate_roots(include_ambient=True)
        self.assertIn(self.tmp, roots)
        self.assertEqual(logwatch.INSTALL_CACHE.read_text(encoding="utf-8"), str(self.tmp))


if __name__ == "__main__":
    unittest.main()
