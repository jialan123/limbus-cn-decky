# 一键把桥接 DLL 注入正在运行的 Limbus Company。
# 用法：右键「使用 PowerShell 运行」，或在终端执行
#   powershell -ExecutionPolicy Bypass -File inject-bridge.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$injector = Join-Path $root "注入.exe"
$dll = Join-Path $root "SmartP.bridge.dll"

$game = Get-Process LimbusCompany -ErrorAction SilentlyContinue
if (-not $game) {
    Write-Host "游戏没有运行。请先启动 Limbus Company。" -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path $injector)) {
    Write-Host "缺少注入.exe：$injector" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $dll)) {
    Write-Host "缺少 SmartP.bridge.dll：$dll" -ForegroundColor Red
    exit 1
}

$modules = & $injector --list LimbusCompany 2>&1 | Out-String
if ($modules -match "SmartP") {
    Write-Host "桥接已经在游戏进程里，无需重复注入。" -ForegroundColor Green
    exit 0
}

Write-Host "正在注入桥接 …"
& $injector LimbusCompany $dll
if ($LASTEXITCODE -ne 0) {
    Write-Host "注入失败。若游戏刚启动，请等标题画面出现后再试一次。" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "注入完成。到游戏里按一次 P 键，日志出现 rule=id.index_prescript 即为生效。" -ForegroundColor Green
Write-Host "日志： %LOCALAPPDATA%\SmartP\smartp.log"