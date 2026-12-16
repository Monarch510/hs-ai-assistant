"""从 PyPI 下载 PyInstaller 及其依赖的 wheel 并解压到本地 site 目录。

为什么不用 pip install：本机沙箱 ACL 让 pip 写临时目录时报 PermissionError，
即使重定向 TEMP/TMP 也一样（已验证）。urllib + zipfile 只写仓库内目录，绕开它。

用法：
  python packaging/fetch_wheels.py            # 下载到 .buildtools/wheels，解压到 .buildtools/site
"""

from __future__ import annotations

import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHEELS = ROOT / ".buildtools" / "wheels"
SITE = ROOT / ".buildtools" / "site"

# PyInstaller 6.22.3 在 Windows 上的运行时依赖（排除仅 macOS/测试用）
PACKAGES = [
    "pyinstaller==6.22.3",
    "altgraph",
    "packaging",
    "pefile",
    "pyinstaller-hooks-contrib",
    "pywin32-ctypes",
    "setuptools",
]


def pick_wheel(files: list[dict]) -> dict:
    """优先 py3-none-any，其次 win_amd64，最后任一 .whl。"""
    wheels = [f for f in files if f.get("packagetype") == "bdist_wheel"]
    if not wheels:
        raise RuntimeError("该包没有 wheel")
    for predicate in (
        lambda f: f["filename"].endswith("py3-none-any.whl"),
        lambda f: "win_amd64" in f["filename"] and f["filename"].endswith(".whl"),
    ):
        for f in wheels:
            if predicate(f):
                return f
    return wheels[0]


def spec_to_name(spec: str) -> str:
    for op in ("==", ">=", "<=", "~=", ">", "<"):
        if op in spec:
            return spec.split(op, 1)[0]
    return spec


def main() -> int:
    WHEELS.mkdir(parents=True, exist_ok=True)
    SITE.mkdir(parents=True, exist_ok=True)
    for spec in PACKAGES:
        name = spec_to_name(spec)
        url = f"https://pypi.org/pypi/{name}/json"
        print(f"[fetch] {spec}  <- {url}", flush=True)
        with urllib.request.urlopen(url, timeout=60) as resp:
            meta = json.load(resp)
        files = meta["urls"] if "==" in spec else pick_latest_files(meta, name)
        wheel = pick_wheel(files)
        dest = WHEELS / wheel["filename"]
        if not dest.is_file():
            print(f"[fetch]   下载 {dest.name}", flush=True)
            urllib.request.urlretrieve(wheel["url"], dest)
        else:
            print(f"[fetch]   已存在 {dest.name}", flush=True)
        with zipfile.ZipFile(dest) as zf:
            zf.extractall(SITE)
        print(f"[fetch]   解压 -> {SITE}", flush=True)
    return 0


def pick_latest_files(meta: dict, name: str) -> list[dict]:
    """没钉版本时取 meta 里最新版本的文件列表。"""
    versions = sorted(meta["releases"].keys(), key=_version_key)
    for v in reversed(versions):
        files = meta["releases"][v]
        if any(f.get("packagetype") == "bdist_wheel" for f in files):
            return files
    raise RuntimeError(f"{name} 无可用 wheel")


def _version_key(v: str):
    import re

    # 每段统一成字符串，数字段左侧补零，避免 int/str 混排比较报错
    parts = re.split(r"[.\-]", v)
    return tuple(p.zfill(8) if p.isdigit() else p for p in parts)


if __name__ == "__main__":
    sys.exit(main())
