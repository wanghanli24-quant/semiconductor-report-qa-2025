# 只处理本项目启动时登记、并且进程身份仍一致的服务。
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$stateDir = Join-Path $PSScriptRoot 'data\index'
$entry = Join-Path $PSScriptRoot 'app.py'
$stopped = 0
foreach ($role in @('app-worker', 'app', 'gemma')) {
    $file = Join-Path $stateDir "$role.pid.json"
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { continue }
    try {
        $record = Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json
        $processId = [int]$record.Id
        if ($processId -le 0) { continue }
        $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if (-not $process) { continue }
        $info = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId = $processId"
        if (-not $info) { continue }
        $line = [string]$info.CommandLine
        $same = $info.CreationDate.ToUniversalTime().Ticks.ToString() -eq $record.Started -and
            $info.ExecutablePath -and $info.ExecutablePath -eq $record.Executable -and
            $line -and $line -ceq $record.CommandLine
        if ($role -eq 'gemma') {
            $same = $same -and $line.Contains('--host 127.0.0.1 --port 18085 ') -and $line.Contains('--alias gemma-local ')
        } else {
            $same = $same -and $line.Contains($entry) -and $info.Name -match '^python([0-9.]*)\.exe$'
        }
        if (-not $same) { Write-Warning "PID $processId 身份与启动记录不符，已跳过。"; continue }
        if (-not $process.HasExited) {
            Stop-Process -InputObject $process
            [void]$process.WaitForExit(4000)
            Write-Host "已停止 $role，PID $processId。"
            $stopped++
        }
    } catch { Write-Warning "$role 未停止。$($_.Exception.Message)" }
}
if ($stopped -eq 0) { Write-Host '没有可安全停止的本项目进程。已存在的外部服务不会被关闭。' }
