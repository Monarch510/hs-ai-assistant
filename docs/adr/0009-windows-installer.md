# ADR-0009 Windows 安装包

## 背景
用户要一个真正的 `setup.exe` 安装包（含快捷方式与卸载），而不是「双击 bat」。运行时仍是纯标准库 Python，不变；打包工具（PyInstaller、Inno Setup）只在构建时用，不进运行时依赖。

## 目标
- 产出 `dist/Setup.exe`。
- 安装后免 Python 可运行。
- 数据写到安装目录（exe 同目录），而不是 `%TEMP%/_MEIPASS`。
- 卸载保留对局数据。

## 方案
1. `hsai/paths.py` 冻结兼容：`import sys`，`if getattr(sys, "frozen", False) and getattr(sys, "executable", ""): ROOT = Path(sys.executable).resolve().parent`，否则保持 `Path(__file__).resolve().parent.parent`。data 子路径不变。
2. PyInstaller onefile 两个入口：控制台版 `hsai.exe`（跑 `cards --update` / `setup-log --auto` / `ui --check` 等 CLI）和无控制台版 `炉石传说AI助手.exe`（入口调用 `hsai.cli.main(["ui"] + sys.argv[1:])`）。用 `packaging/hsai.spec` 统一配置；随包附带 `data/effects.json` 和当前 `data/cards_zhCN.json`（离线首启）。
3. Inno Setup `.iss`（`packaging/Setup.iss`）：`DefaultDirName={localappdata}\Programs\炉石传说AI助手`，`PrivilegesRequired=lowest`，建开始菜单与桌面快捷方式指向无控制台 exe，卸载用 `UninstallDelete` 只删安装文件、不删 data 下用户数据。
4. `packaging/build.ps1`：从 PyPI JSON 取 wheel URL，用 `urllib` 直接下载 PyInstaller 及其依赖到 `.buildtools/wheels`，解压进 `.buildtools/site`（pip install 在本机因沙箱 ACL 写临时目录 PermissionError 会失败，即使重定向 TEMP/TMP 也失败，已验证），设 `PYTHONPATH` 调 `python -m PyInstaller`；ISCC 用已下载的 `.buildtools/innosetup-6.7.4.exe` 静默安装到 `.buildtools/InnoSetup6`（`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=...`，注意本会话非管理员、注册表写入可能被沙箱拒绝；若静默安装失败，退回用 PyPI 的 forgepack 3.1.2 wheel 里的 forgecc.exe 编译 .iss，它是 .iss 兼容的）。产出 `dist/Setup.exe`。

## 影响范围
新增 `packaging/` 与 `docs/adr/0009`，改 `hsai/paths.py`、`tests/` 新增回归测试、`.gitignore`；不动门面和其他模块。

## 验证
- 相关测试绿。
- `build.ps1` 能产出 `Setup.exe`。
- 静默安装到临时目录后运行 `ui --check` 与 `--demo` 无异常。
- 数据文件写在安装目录而非 `%TEMP%/_MEIPASS`。
- 卸载后 data 仍在。
