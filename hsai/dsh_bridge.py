"""把「引擎认不出的牌」交给 DSH 里的 AI 处理。

为什么不是局末自动跑
--------------------
`AGENTS.md` 的硬规矩是「运行时不得自动改 data/effects.json」：解析规则一改，
就查不到是哪一局哪条改动，而且会静默影响斩杀估算。所以这里只做两件事：

  · 把待补清单和一段 prompt 放进剪贴板
  · 起一个 DSH web 窗口让人自己去问

按钮点了才动，不动到解析规则。
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import webbrowser

# DSH 自带 CLI：PATH 上那个 0.1.0 与当前 credentials 格式不兼容，一跑就崩
# （credentials-local: version must be a string）。所以优先用应用自带的这份。
BUNDLED_CLI = Path(os.environ.get("LOCALAPPDATA", "")) / (
    "Programs/DeepSeek Harness/resources/runtime/cli/bin/dsh.cmd")
DEFAULT_PORT = 5577


def cli_path() -> Path | None:
    """找可用的 dsh。环境变量优先，其次应用自带，最后才是 PATH。"""
    env = os.environ.get("HSAI_DSH_CLI", "")
    if env and Path(env).exists():
        return Path(env)
    if BUNDLED_CLI.exists():
        return BUNDLED_CLI
    found = shutil.which("dsh")
    return Path(found) if found else None


def launch(port: int = DEFAULT_PORT) -> tuple[bool, str]:
    """起一个 DSH web 窗口并打开浏览器；返回 (是否起来了, 说明)。

    窗口关掉后服务进程仍在，这是 DSH web 的既有行为，不在这里清理。
    """
    cli = cli_path()
    if cli is None:
        return False, "没找到 dsh：请手动打开 DeepSeek Harness"
    url = f"http://127.0.0.1:{port}/"
    if not _port_free(port):
        # 已经开着一个就别再起第二个（同端口起不来，还会弹一串版本警告）
        webbrowser.open(url)
        return True, f"已在 {url} 打开"
    cmd = [str(cli), "web", "--port", str(port), "--no-open"]
    try:
        subprocess.Popen(
            cmd,
            cwd=str(Path.home()),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"起 dsh 失败：{type(exc).__name__}"
    # 服务要几秒才监听：等一会儿再开浏览器，否则会看到「无法访问」
    threading.Timer(6.0, lambda: webbrowser.open(url)).start()
    return True, f"正在启动 DSH（{url}），几秒后自动打开"


def _port_free(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def copy_to_clipboard(widget: object, text: str) -> bool:
    """把 prompt 放进剪贴板。替身控件没有剪贴板接口，失败就当没复制。"""
    try:
        widget.clipboard_clear()          # type: ignore[attr-defined]
        widget.clipboard_append(text)     # type: ignore[attr-defined]
    except Exception:      # 替身控件没有剪贴板；被别的程序占住也会抛
        return False
    return True
