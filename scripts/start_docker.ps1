<#
.SYNOPSIS
    Docker Compose 一键检测并拉起 AI Ticket 全容器服务。
#>
[CmdletBinding()]
param(
    [switch]$NoBuild
)

$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

Write-Host "[AI-Ticket] 1. 检查宿主机 Hyper-V 与 Docker 引擎状态..."
$hyper = (Get-CimInstance Win32_ComputerSystem).HypervisorPresent
if (-not $hyper) {
    Write-Error "检测到当前 Windows 虚拟化层 (HypervisorPresent) 未开启，Docker 引擎无法启动。请先以管理员身份运行启用虚拟化命令并重启电脑。"
    exit 1
}

try {
    docker info --format "{{.ServerVersion}}" | Out-Null
} catch {
    Write-Error "Docker Desktop 引擎未响应，请先打开 Docker Desktop 并等待左下角状态变为运行中。"
    exit 1
}

Push-Location $RootDir
try {
    if ($NoBuild) {
        Write-Host "[AI-Ticket] 2. 正在启动容器集群 (docker compose up -d)..."
        docker compose up -d
    } else {
        Write-Host "[AI-Ticket] 2. 正在构建并启动容器集群 (docker compose up --build -d)..."
        docker compose up --build -d
    }
    docker compose ps
} finally {
    Pop-Location
}
