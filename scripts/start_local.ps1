<#
.SYNOPSIS
    本地一键启动 AI Ticket 全栈服务（Mock Feishu 9000 + FastAPI 8000 + Vue3 3000）。
    随版本迭代同步维护，自动清理旧端口占用、加载 .env 密钥并探活全部接口。
#>
[CmdletBinding()]
param(
    [switch]$RebuildFrontend,
    [switch]$Wait,
    [string]$DatabaseUrl = "sqlite:///./data/tickets.db"
)

$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$EnvFile = Join-Path $RootDir ".env"
$EnvExample = Join-Path $RootDir ".env.example"
$LogDir = Join-Path $RootDir ".runtime_logs"

if (-not (Test-Path $EnvFile)) {
    if (Test-Path $EnvExample) {
        Copy-Item $EnvExample $EnvFile
        Write-Host "[AI-Ticket] 已根据 .env.example 自动生成 .env，请确认其中的 MODEL_API_KEY 已填写。"
    } else {
        throw "未找到 .env 与 .env.example，无法启动。"
    }
}

# 读取 .env 到字典（绝不在日志中输出任何 KEY 明文）
$envMap = @{}
Get-Content $EnvFile -Encoding UTF8 | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $idx = $line.IndexOf("=")
        $k = $line.Substring(0, $idx).Trim()
        $v = $line.Substring($idx + 1).Trim()
        $envMap[$k] = $v
    }
}

# 若 .env 中未填写密钥但系统环境变量存在 MIMO_API_KEY，则自动继承
if ((-not $envMap["MODEL_API_KEY"] -or $envMap["MODEL_API_KEY"] -eq "your_model_api_key_here") -and $env:MIMO_API_KEY) {
    $envMap["MODEL_API_KEY"] = $env:MIMO_API_KEY
}
if ((-not $envMap["MIMO_API_KEY"]) -and $env:MIMO_API_KEY) {
    $envMap["MIMO_API_KEY"] = $env:MIMO_API_KEY
}

# 先优雅释放残留端口
& (Join-Path $PSScriptRoot "stop_local.ps1")

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}

$FrontendDir = Join-Path $RootDir "frontend"
$DistDir = Join-Path $FrontendDir "dist"
if ($RebuildFrontend -or -not (Test-Path $DistDir)) {
    Write-Host "[AI-Ticket] 正在安装依赖并构建前端产物..."
    Push-Location $FrontendDir
    try {
        if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
            npm install | Out-Host
        }
        npm run build | Out-Host
    } finally {
        Pop-Location
    }
}

# 1. 启动独立飞书 Mock 服务（端口 9000）
$MockDir = Join-Path $RootDir "backend\mock_feishu"
$MockOut = Join-Path $LogDir "mock_feishu.out.log"
$MockErr = Join-Path $LogDir "mock_feishu.err.log"
Start-Process -FilePath "python" `
    -ArgumentList @("-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "9000") `
    -WorkingDirectory $MockDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $MockOut `
    -RedirectStandardError $MockErr | Out-Null

# 2. 启动 FastAPI 后端服务（端口 8000，注入本地直连地址）
$BackendDir = Join-Path $RootDir "backend"
$BackendOut = Join-Path $LogDir "backend.out.log"
$BackendErr = Join-Path $LogDir "backend.err.log"

$env:MODEL_BASE_URL = if ($envMap["MODEL_BASE_URL"]) { $envMap["MODEL_BASE_URL"] } else { "https://api.xiaomimimo.com/v1" }
$env:MODEL_API_KEY = $envMap["MODEL_API_KEY"]
$env:MODEL_NAME = if ($envMap["MODEL_NAME"]) { $envMap["MODEL_NAME"] } else { "mimo-v2.6-flash" }
$env:MIMO_BASE_URL = if ($envMap["MIMO_BASE_URL"]) { $envMap["MIMO_BASE_URL"] } else { "https://api.xiaomimimo.com/v1" }
$env:MIMO_API_KEY = $envMap["MIMO_API_KEY"]
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
$env:OLLAMA_DEFAULT_MODEL = if ($envMap["OLLAMA_DEFAULT_MODEL"]) { $envMap["OLLAMA_DEFAULT_MODEL"] } else { "deepseek-r1:1.5b" }
$env:FEISHU_WEBHOOK_URL = "http://127.0.0.1:9000/webhook"
$env:FEISHU_TIMEOUT_SECONDS = if ($envMap["FEISHU_TIMEOUT_SECONDS"]) { $envMap["FEISHU_TIMEOUT_SECONDS"] } else { "8" }
$env:DATABASE_URL = $DatabaseUrl

Start-Process -FilePath "python" `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkingDirectory $BackendDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $BackendOut `
    -RedirectStandardError $BackendErr | Out-Null

# 3. 启动前端 Vite 预览服务（端口 3000，含 /api 反向代理）
$FrontOut = Join-Path $LogDir "frontend.out.log"
$FrontErr = Join-Path $LogDir "frontend.err.log"
$npmExe = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npmExe) { $npmExe = "npm" }
Start-Process -FilePath $npmExe `
    -ArgumentList @("run", "preview", "--", "--port", "3000") `
    -WorkingDirectory $FrontendDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $FrontOut `
    -RedirectStandardError $FrontErr | Out-Null

# 4. 健康探活等待
function Wait-HttpReady {
    param([string]$Url, [int]$TimeoutSec = 25)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400) {
                return $true
            }
        } catch {}
        Start-Sleep -Milliseconds 400
    }
    return $false
}

$okMock = Wait-HttpReady -Url "http://127.0.0.1:9000/health"
$okBack = Wait-HttpReady -Url "http://127.0.0.1:8000/api/health"
$okFront = Wait-HttpReady -Url "http://127.0.0.1:3000/"

if (-not ($okMock -and $okBack -and $okFront)) {
    Write-Warning "部分服务未能按时就绪: Mock=$okMock, Backend=$okBack, Frontend=$okFront。请检查 .runtime_logs 目录下的日志。"
    exit 1
}

Write-Host ""
Write-Host "============================================================"
Write-Host " AI Ticket 本地全栈服务已启动就绪"
Write-Host "------------------------------------------------------------"
Write-Host " 用户端（提交与查询） : http://localhost:3000/"
Write-Host " 管理端（处理工作台） : http://localhost:3000/admin"
Write-Host " 飞书 Mock 实时监控   : http://localhost:9000/"
Write-Host " 后端 Swagger 文档    : http://localhost:8000/docs"
Write-Host " 停止全部服务命令     : .\scripts\stop_local.ps1"
Write-Host "============================================================"

if ($Wait) {
    Write-Host "[AI-Ticket] 已启用 -Wait 阻塞驻留模式（按 Ctrl+C 退出）。"
    while ($true) {
        Start-Sleep -Seconds 5
    }
}
