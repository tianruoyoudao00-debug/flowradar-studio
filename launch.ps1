param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$port = 8765
$webUrl = "http://127.0.0.1:$port"
function Test-Studio {
    try { $reply = Invoke-RestMethod "$webUrl/api/health" -TimeoutSec 2; return $reply.name -eq 'FlowRadar Studio' } catch { return $false }
}
try {
    if (-not (Test-Studio)) {
        $pythonPath = Join-Path $projectRoot '.runtime\pythonw.exe'
        if (-not (Test-Path -LiteralPath $pythonPath)) { $pythonPath = Join-Path $projectRoot '.venv\Scripts\pythonw.exe' }
        if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Python runtime missing. Please run setup.ps1 first.' }
        $workspacePath = Join-Path $projectRoot 'workspace'
        New-Item -ItemType Directory -Path $workspacePath -Force | Out-Null
        $process = Start-Process -FilePath $pythonPath -ArgumentList '-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',"$port" -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $workspacePath 'server.log') -RedirectStandardError (Join-Path $workspacePath 'server-error.log') -PassThru
        Set-Content -LiteralPath (Join-Path $workspacePath 'server.pid') -Value $process.Id
        for ($attempt = 0; $attempt -lt 40; $attempt++) { if (Test-Studio) { break }; Start-Sleep -Milliseconds 500 }
        if (-not (Test-Studio)) { throw 'Studio failed to start. See workspace\server-error.log. Port 8765 may be occupied.' }
    }
    if (-not $NoBrowser) { Start-Process $webUrl }
} catch {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($_.Exception.Message, 'FlowRadar Studio') | Out-Null
    exit 1
}
