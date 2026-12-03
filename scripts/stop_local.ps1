<#
.SYNOPSIS
    一键停止本地运行中的 AI Ticket 三服务（端口 3000 / 8000 / 9000）。
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "SilentlyContinue"
$targetPorts = @(3000, 8000, 9000)

Write-Host "[AI-Ticket] 正在检查并释放本地服务端口 (3000 / 8000 / 9000)..."

foreach ($port in $targetPorts) {
    $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($listeners) {
        $pids = $listeners | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            if ($procId -gt 0) {
                $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
                $procName = if ($proc) { $proc.ProcessName } else { "unknown" }
                Write-Host "  - 停止端口 $port 占用进程 PID=$procId ($procName)"
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

Start-Sleep -Milliseconds 600
Write-Host "[AI-Ticket] 本地服务端口清理完成。"
