# Windows PowerShell 5.1 / PowerShell 7
[CmdletBinding()]
param([string]$ServerExe, [string]$ModelPath)
$ErrorActionPreference = 'Stop'
$homeDir = Split-Path -Parent $PSScriptRoot
$stateDir = Join-Path $PSScriptRoot 'data\index'
$entry = Join-Path $PSScriptRoot 'app.py'
$web = 'http://127.0.0.1:18086'
$llm = 'http://127.0.0.1:18085'

function Test-LocalApi([string]$Uri) {
    # 直接请求回环地址，不走系统代理或重定向。
    $req = [Net.HttpWebRequest]::Create($Uri)
    $req.Proxy = $null
    $req.Timeout = 2000
    $req.AllowAutoRedirect = $false
    try {
        $res = $req.GetResponse()
        try {
            $reader = New-Object System.IO.StreamReader($res.GetResponseStream())
            $body = $reader.ReadToEnd() | ConvertFrom-Json
            if ($Uri.EndsWith('/health')) { return $body.status -eq 'ok' }
            return ($null -ne $body.companies -and $null -ne $body.chunks)
        } finally { $res.Close() }
    } catch { return $false }
}
function Save-ProcessRecord([string]$Role, [int]$ProcessId, [int]$ParentId) {
    $info = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId = $ProcessId"
    if (-not $info -or ($ParentId -and $info.ParentProcessId -ne $ParentId)) { return }
    [pscustomobject]@{
        Id = $ProcessId
        Started = $info.CreationDate.ToUniversalTime().Ticks.ToString()
        Executable = $info.ExecutablePath
        CommandLine = $info.CommandLine
    } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $stateDir "$Role.pid.json") -Encoding UTF8
}
function Start-LocalApi([string]$Role, [string]$Program, [string[]]$Options, [string]$CheckUri, [int]$Port) {
    if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
        throw "端口 $Port 已被占用，未启动 $Role。"
    }
    $errPath = Join-Path $stateDir "$Role.err.log"
    $proc = Start-Process -FilePath $Program -WorkingDirectory $PSScriptRoot -ArgumentList $Options -WindowStyle Hidden -PassThru -RedirectStandardError $errPath -RedirectStandardOutput (Join-Path $stateDir "$Role.out.log")
    Save-ProcessRecord $Role $proc.Id 0
    for ($n = 0; $n -lt 90; $n++) {
        if ($proc.HasExited) { break }
        if (Test-LocalApi $CheckUri) {
            # Windows venv 可能由启动器派生真正的 Python 进程。
            if ($Role -eq 'app') {
                $listener = Get-NetTCPConnection -State Listen -LocalAddress '127.0.0.1' -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($listener -and $listener.OwningProcess -ne $proc.Id) {
                    Save-ProcessRecord 'app-worker' $listener.OwningProcess $proc.Id
                }
            }
            return
        }
        Start-Sleep -Seconds 1
    }
    throw "$Role 启动失败或超时，请查看 $errPath"
}

$previous = @{}
foreach ($key in @('TEMP','TMP','PYTHONUTF8','PYTHONDONTWRITEBYTECODE','OPENBLAS_NUM_THREADS','LLAMA_CACHE')) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}
try {
    $tempDir = Join-Path $homeDir '缓存\tmp'
    if (Test-Path -LiteralPath $tempDir -PathType Container) {
        $env:TEMP = $tempDir
        $env:TMP = $tempDir
        $env:LLAMA_CACHE = $tempDir
    }
    $env:PYTHONUTF8 = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:OPENBLAS_NUM_THREADS = '1'
    $ready = Test-LocalApi "$web/api/info"
    if (-not $ready) {
        foreach ($item in @($entry, (Join-Path $stateDir 'signature'), (Join-Path $stateDir 'bge.npy'), (Join-Path $stateDir 'bm25.npz'))) {
            if (-not (Test-Path -LiteralPath $item -PathType Leaf)) { throw "缺少 $item，请按 README 完成建库。" }
        }
        $python = Join-Path $homeDir '.venv\Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { $python = (Get-Command python -CommandType Application | Select-Object -First 1).Source }
    }
    if (Test-LocalApi "$llm/health") {
        Write-Host '已检测到本机模型服务，沿用现有进程。'
    } else {
        try {
            if (-not $ServerExe) { $ServerExe = Join-Path $homeDir '工具\llama-b13171\llama-server.exe' }
            if (-not $ModelPath -and (Test-Path -LiteralPath 'D:\AI' -PathType Container)) {
                $ModelPath = Get-ChildItem -LiteralPath 'D:\AI' -Recurse -File -Filter 'gemma-3-4b-it-Q4_K_M.gguf' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
            }
            if (-not $ModelPath -or -not (Test-Path -LiteralPath $ModelPath -PathType Leaf) -or -not (Test-Path -LiteralPath $ServerExe -PathType Leaf)) {
                throw '未找到 llama-server 或 Gemma 权重，可传入 -ServerExe 和 -ModelPath。'
            }
            $model = (Resolve-Path -LiteralPath $ModelPath).Path
            $bin = (Resolve-Path -LiteralPath $ServerExe).Path
            $options = @('-m', ('"{0}"' -f $model), '--host', '127.0.0.1', '--port', '18085', '-c', '8192', '-np', '1', '-ngl', '99', '--alias', 'gemma-local', '--no-ui', '--cors-origins', 'localhost', '--no-cors-credentials')
            Start-LocalApi 'gemma' $bin $options "$llm/health" 18085
        } catch {
            Write-Warning "$($_.Exception.Message) 仍可使用结构化问答和证据检索。"
        }
    }
    if (-not $ready) {
        Start-LocalApi 'app' $python @('-B','-X','utf8','-u',('"{0}"' -f $entry)) "$web/api/info" 18086
    }
    Write-Host "浏览器访问 $web/"
} finally {
    foreach ($key in $previous.Keys) { [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process') }
}
