"""沙箱内跑全量测试：python tests/run_tests.py [选项] [模块名...]

为什么需要它
-----------
Windows + DSH 沙箱下，目录若以 0o700 创建，当前进程连列目录都会被拒；
而 tempfile.mkdtemp 恰好用 0o700，于是所有 TemporaryDirectory 用例在
tearDown 里 PermissionError。这里把 mkdir 的 mode 统一改成 0o777 绕过。

按类别跑
--------
界面试例只占两成、却吃掉六成耗时 —— 每次 Overlay() 要建六扇窗再拆六扇。
改引擎时没必要等它：

    python tests/run_tests.py --list               # 看分组，不跑
    python tests/run_tests.py --fast               # 跳过界面层，约 2.5 分钟
    python tests/run_tests.py --group ui           # 只跑界面层，约 3.5 分钟
    python tests/run_tests.py --group engine       # 只跑引擎层
    python tests/run_tests.py --group state data   # 可以选多组
    python tests/run_tests.py                      # 全量（提交前跑这个）

分组不靠手写名单：按每个测试文件真正 import 了哪些 hsai 子模块自动归档，
新加测试不用来这里登记，也不会因为忘了登记而静默漏跑。一个文件可以同时
属于几组（比如既建窗又调引擎），那就在每组里都会出现。

正常环境（CI / 本机直接开终端）请用：
    python -m unittest discover -s tests
"""

from __future__ import annotations

import argparse
import ast
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_mkdir = os.mkdir


def _mkdir_open(path, mode=0o777, *args, **kwargs):
    return _mkdir(path, 0o777, *args, **kwargs)


os.mkdir = _mkdir_open
import tempfile  # noqa: E402

tempfile._os.mkdir = _mkdir_open

# tempfile.gettempdir() 会跳过不存在的候选目录、最后回退到 os.getcwd()，临时目录就落进仓库根；
# 先把 TMP/TEMP 指的目录真建出来，再清掉 tempfile 可能已缓存的旧回退值。
_TMP = (os.environ.get("TMP") or os.environ.get("TEMP")
        or os.path.join(ROOT, "data", ".tmp-test"))
os.makedirs(_TMP, exist_ok=True)
os.environ["TMP"] = os.environ["TEMP"] = _TMP
tempfile.tempdir = None

TESTS_DIR = os.path.join(ROOT, "tests")

# 组名 -> 该组关心的 hsai 子模块前缀。前缀按「模块名等于它或以它加下划线开头」匹配，
# 所以 model 命中 model / model_effects / model_eval，learn 命中 learn / learn_optimize。
GROUP_DEPS: dict[str, tuple[str, ...]] = {
    "engine": ("model", "policy", "advisor"),
    "state": ("state", "powerlog", "live", "logwatch"),
    "data": ("cards", "effects", "effect", "decks", "tags", "tag_rules",
             "tag_weights", "paths", "mulligan", "meta", "infer"),
    "learn": ("learn", "memory", "ai", "review", "sim"),
    "cli": ("cli",),
    "ui": (),  # 特殊：看是否 import 了 tests._ui_support
}


def _imports(path: str) -> tuple[set[str], set[str]]:
    """返回 (import 的 hsai 子模块名, import 的 tests 子模块名)。"""
    tree = ast.parse(open(path, encoding="utf-8-sig").read())
    hsai: set[str] = set()
    local: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == "hsai":
                # from hsai import advisor, cards —— 名字本身就是子模块
                hsai.update(a.name for a in node.names)
                continue
            if node.module == "tests":
                # from tests import _ui_support —— 名字本身就是 tests 下的子模块
                local.update(a.name for a in node.names)
                continue
            if node.module:
                names = [node.module]
            elif node.level:  # from . import x —— tests 内部相对导入
                names = []
                local.update(a.name for a in node.names)
            else:
                names = [a.name for a in node.names]
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        else:
            continue
        for name in names:
            parts = name.split(".")
            if parts[0] == "hsai" and len(parts) > 1:
                hsai.add(parts[1])
            elif parts[0] == "tests" and len(parts) > 1:
                local.add(parts[1])
    return hsai, local


def test_modules() -> list[str]:
    return sorted(
        f[:-3] for f in os.listdir(TESTS_DIR)
        if f.startswith("test_") and f.endswith(".py")
    )


def classify() -> dict[str, set[str]]:
    """组名 -> 属于该组的测试模块集合。"""
    mods = test_modules()
    imported = {m: _imports(os.path.join(TESTS_DIR, f"{m}.py")) for m in mods}
    groups: dict[str, set[str]] = {}
    for group, deps in GROUP_DEPS.items():
        if group == "ui":
            ui = {m for m in mods
                  if "_ui_support" in imported[m][1]
                  or any(mod == "ui" or mod.startswith("ui_") for mod in imported[m][0])}
            # 复用界面测试里的 _Case 的，也会建窗，同样算界面层
            while True:
                grown = ui | {m for m in mods if imported[m][1] & ui}
                if grown == ui:
                    break
                ui = grown
            groups[group] = ui
            continue
        groups[group] = {
            m for m in mods
            if any(mod == dep or mod.startswith(dep + "_")
                   for mod in imported[m][0] for dep in deps)
        }
    return groups


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="run_tests.py", description="按类别选测试跑")
    ap.add_argument("names", nargs="*", help="只跑这些模块名（tests.xxx 可省略）")
    ap.add_argument("--group", nargs="+", metavar="NAME",
                    choices=sorted(GROUP_DEPS), default=None,
                    help="只跑这些组：" + "、".join(sorted(GROUP_DEPS)))
    ap.add_argument("--fast", action="store_true", help="跳过界面层")
    ap.add_argument("--list", action="store_true", help="列出分组后退出")
    args = ap.parse_args(argv)

    groups = classify()
    unclassified = [m for m in test_modules()
                    if not any(m in groups[g] for g in groups)]
    if args.list:
        for name in test_modules():
            tag = "、".join(g for g in sorted(groups) if name in groups[g])
            print(f"{name:<34} {tag or '（未归类）'}")
        print(f"\n共 {len(test_modules())} 个文件"
              f"；" + "、".join(f"{g} {len(groups[g])}" for g in sorted(groups)))
        if unclassified:
            print(f"\n未归类 {len(unclassified)} 个："
                  + "、".join(unclassified)
                  + " —— 加新测试文件要回 GROUP_DEPS / classify() 登记")
            return 1
        return 0

    loader = unittest.TestLoader()
    if args.names:
        picked = [n if n.startswith("tests.") else f"tests.{n}" for n in args.names]
        suite = loader.loadTestsFromNames(picked)
    elif args.group or args.fast:
        if args.group:
            picked = set().union(*(groups[g] for g in args.group))
        else:
            picked = set(test_modules())
        if args.fast:
            picked -= groups["ui"]
        # 未归类的文件不属于任何组，--group 选不中它们，得说一声
        if args.group and unclassified:
            print(f"警告：{len(unclassified)} 个文件未归类（"
                  + "、".join(unclassified)
                  + "），不属于所选组，本次没跑；--fast 和全量会跑到它们。",
                  file=sys.stderr)
        # tests/ 没有 __init__.py，靠命名空间包按 tests.xxx 导入
        suite = loader.loadTestsFromNames([f"tests.{n}" for n in sorted(picked)])
    else:
        # tests/ 不是包（无 __init__.py），discover 的 top_level_dir 必须就是它
        suite = loader.discover(TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
