# Windows 构建脚本：产出 dist/Setup.exe
# 用法（在仓库根目录）：powershell -ExecutionPolicy Bypass -File packaging\build.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = "C:\Users\14340\AppData\Local\Python\pythoncore-3.14-64\python.exe"
if (-not (Test-Path $py)) { $py = (Get-Command python).Source }

$env:PYTHONPATH = (Join-Path $root ".buildtools\site")
$env:PYTHONDONTWRITEBYTECODE = "1"

Write-Host "`n== 1/3 下载 PyInstaller 及依赖 =="
& $py (Join-Path $PSScriptRoot "fetch_wheels.py")
if ($LASTEXITCODE -ne 0) { throw "fetch_wheels.py 失败" }

Write-Host "`n== 2/3 PyInstaller 打包两个 exe =="
& $py -m PyInstaller --noconfirm --distpath (Join-Path $root "dist") --workpath (Join-Path $root ".buildtmp\pyinstaller") (Join-Path $PSScriptRoot "hsai.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败" }

Write-Host "`n== 3/3 编译 Setup.exe =="
$iss = Join-Path $PSScriptRoot "Setup.iss"
$isccExe = Join-Path $root ".buildtools\InnoSetup6\ISCC.exe"
if (-not (Test-Path $isccExe)) {
    $installer = Join-Path $root ".buildtools\innosetup-6.7.4.exe"
    if (-not (Test-Path $installer)) { throw "找不到 Inno Setup 安装包：$installer" }
    Write-Host "静默安装 Inno Setup 6.7.4 ..."
    $args = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=$(Join-Path $root '.buildtools\InnoSetup6')")
    $p = Start-Process -FilePath $installer -ArgumentList $args -Wait -PassThru
    if ($p.ExitCode -ne 0 -or -not (Test-Path $isccExe)) {
        throw "Inno Setup 静默安装失败（退出码 $($p.ExitCode)，可能被沙箱拒绝写注册表）。"
    }
}
& $isccExe $iss
if ($LASTEXITCODE -ne 0) { throw "ISCC 编译失败" }

$setup = Join-Path $root "dist\Setup.exe"
if (-not (Test-Path $setup)) { throw "未产出 $setup" }
Write-Host "`n完成：$setup"
