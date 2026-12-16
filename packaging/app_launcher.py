"""无控制台 exe 的入口：等价于 `python -m hsai ui`。

命令行参数原样透传，所以 `炉石传说AI助手.exe --check` / `--demo` 仍可用。
单独成文件是为了让 PyInstaller 的 console=False 构建有干净的入口。
"""

from __future__ import annotations

import sys

from hsai.cli import main

raise SystemExit(main(["ui"] + sys.argv[1:]))
