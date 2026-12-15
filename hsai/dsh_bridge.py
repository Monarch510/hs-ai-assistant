"""把「引擎认不出的牌」交给 DSH 里的 AI 处理。

为什么不是局末自动跑
--------------------
`AGENTS.md` 的硬规矩是「运行时不得自动改 data/effects.json」：解析规则一改，
就查不到是哪一局哪条改动，而且会静默影响斩杀估算。所以这里只做两件事：

  · 把待补清单和一段 prompt 写进桥接文件，DSH 侧插件读到后在对应工作区开会话
  · 起一个 DSH web 窗口

按钮点了才动，不动到解析规则。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

# 桥接文件：本侧写入，DSH 侧插件（tools/dsh-hsai-bridge）读走后开会话。
# 双方各自独立推导同一路径，不经过任何配置。
REQUEST_FILE = Path.home() / ".dsh" / "hsai-bridge-request.json"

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


def queue_request(prompt: str, workspace_path: str) -> bool:
    """把待办写进桥接文件，等 DSH 侧插件读走。失败返回 False。"""
    payload = {
        "id": str(time.time_ns()),
        "path": workspace_path,
        "prompt": prompt,
        "ts": time.time(),
    }
    try:
        REQUEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = REQUEST_FILE.with_suffix(REQUEST_FILE.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, REQUEST_FILE)
    except OSError:
        return False
    return True


def launch(port: int = DEFAULT_PORT, prompt: str | None = None,
           workspace_path: str | None = None) -> tuple[bool, str]:
    """把待办交给 DSH（有 prompt 先写桥接文件）并起一个 web 窗口；返回 (是否起来了, 说明)。

    窗口关掉后服务进程仍在，这是 DSH web 的既有行为，不在这里清理。
    """
    queued = False
    if prompt is not None and workspace_path is not None:
        queued = queue_request(prompt, workspace_path)
    cli = cli_path()
    if cli is None:
        return False, "没找到 dsh：请手动打开 DeepSeek Harness"
    url = f"http://127.0.0.1:{port}/"
    if not _port_free(port):
        # 已经开着一个就别再起第二个（同端口起不来，还会弹一串版本警告）。
        # 不带 token：进程启动 token 只对拉起它的终端打印一次，这里拿不到；
        # 靠浏览器里还没过期的会话 cookie（30 天）放行，过期了会提示重开。
        webbrowser.open(url)
        msg = f"已在 {url} 打开"
        return True, (msg + "；清单已交给 DSH" if queued else msg)
    cmd = [str(cli), "web", "--port", str(port), "--no-open"]
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(Path.home()),
            # 不能 DEVNULL：带 token 的入口 URL 只往 stdout 打一次，要截住它
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"起 dsh 失败：{type(exc).__name__}"
    threading.Thread(target=_open_when_ready, args=(proc, url), daemon=True).start()
    msg = f"正在启动 DSH（{url}），就绪后自动打开"
    return True, (msg + "；清单已交给 DSH" if queued else msg)


def _open_when_ready(proc: subprocess.Popen, url: str) -> None:
    """从 dsh 自己的 stdout 里截带启动 token 的 URL，拿到就开它，再放开裸地址。

    裸地址打开会被栅栏挡下（401「authentication required」）；token URL 打开后
    会种下 30 天的会话 cookie，以后裸地址就能直接进。token 只往 stdout 打一次，
    所以必须在这里截住，丢了就只能去拉起它的终端里找。
    """
    authed_url: str | None = None
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("dsh web: http"):
            authed_url = line.split("dsh web: ", 1)[1].strip()
            break
    try:
        proc.stdout.close()
    except OSError:
        pass
    webbrowser.open(authed_url or url)


def _port_free(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) != 0
