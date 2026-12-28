<#
.SYNOPSIS
  Mostra o código de verificação (2FA) atual de um usuário de demonstração dos seeds.
  Só funciona com os e-mails fictícios dos seeds e nunca em produção.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\scripts\windows\codigo-totp.ps1 renata@clinica-alfa.example
#>
param([Parameter(Mandatory = $true)][string]$Email)
$ErrorActionPreference = 'Stop'
$env:Path = (Join-Path $env:USERPROFILE '.local\bin') + ';' + $env:Path
$env:NEUROTHAY_AMBIENTE = 'local'
Push-Location (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\backend'))
try { uv run --quiet python -m neurothay.totp $Email } finally { Pop-Location }
