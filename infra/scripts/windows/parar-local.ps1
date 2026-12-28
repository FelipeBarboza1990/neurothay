<#
.SYNOPSIS
  Desliga o que o iniciar-local.ps1 ligou: janelas da API, do worker e do frontend, e o PostgreSQL.
  Os dados continuam em %LOCALAPPDATA%\NeuroThay (apague a pasta para recomeçar do zero).
#>
$ErrorActionPreference = 'Stop'
$arquivoPids = Join-Path $env:LOCALAPPDATA 'NeuroThay\processos.json'
if (-not (Test-Path $arquivoPids)) { Write-Host 'Nada para desligar.'; exit 0 }
$estado = Get-Content $arquivoPids -Raw | ConvertFrom-Json

foreach ($id in $estado.janelas) {
    # /T encerra a janela e tudo o que ela iniciou (uvicorn, worker, servidor do Next).
    & taskkill.exe /PID $id /T /F 2>$null | Out-Null
}
& (Join-Path $estado.postgres_bin 'pg_ctl.exe') stop -D $estado.postgres_dados -m fast 2>$null | Out-Null
Remove-Item $arquivoPids
Write-Host 'NeuroThay desligado.' -ForegroundColor Green
