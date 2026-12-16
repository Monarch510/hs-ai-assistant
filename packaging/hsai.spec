# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 配置：onefile 两个入口，共享隐藏导入与数据文件。

用法（在仓库根目录）：
  python -m PyInstaller --distpath dist --workpath .buildtmp/pyinstaller packaging/hsai.spec
两个分析阶段分别产出控制台 hsai.exe 与无控制台 炉石传说AI助手.exe。
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent          # packaging/ 的上一级 = 项目根
HIDDEN_IMPORTS = [
    "hsai", "hsai.cli", "hsai.ui", "hsai.model",
    "tkinter",
]
HIDDEN_IMPORTS += collect_submodules("hsai")
HIDDEN_IMPORTS = list(dict.fromkeys(HIDDEN_IMPORTS))  # 去重，保序

DATAS = []
for rel in ("data/effects.json", "data/cards_zhCN.json"):
    src = ROOT / rel
    if src.is_file():
        DATAS.append((str(src), "data"))

# 控制台版：跑 cards --update / setup-log --auto / ui --check 等 CLI
a = Analysis(
    [str(ROOT / "hsai" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data)
exe_console = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    [], name="hsai", debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, upx_exclude=[], console=True,
)

# 无控制台版：启动悬浮窗，入口把 "ui" 放进 argv
b = Analysis(
    [str(ROOT / "packaging" / "app_launcher.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz_b = PYZ(b.pure, b.zipped_data)
exe_gui = EXE(
    pyz_b, b.scripts, b.binaries, b.zipfiles, b.datas,
    [], name="炉石传说AI助手", debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, upx_exclude=[], console=False,
)
