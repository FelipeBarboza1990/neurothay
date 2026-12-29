<#
.SYNOPSIS
  Sobe o NeuroThay completo no Windows sem Docker: PostgreSQL, API, worker e frontend.

.DESCRIPTION
  Só para desenvolvimento e demonstração com dados fictícios (docs/13_tutorial.md).
  Na primeira execução cria um cluster PostgreSQL próprio em %LOCALAPPDATA%\NeuroThay,
  aplica as migrações, cria os logins da aplicação e carrega os seeds. Nas seguintes,
  só religa tudo. Cada serviço abre numa janela própria, com o log visível.

  Pré-requisitos: binários do PostgreSQL 16, uv (Python) e Node.js 24. As bibliotecas nativas
  do WeasyPrint (PDF dos relatórios) são baixadas na primeira execução por instalar-gtk.ps1.

.PARAMETER PgBin
  Pasta com postgres.exe, initdb.exe, pg_ctl.exe e psql.exe. Padrão: $env:NEUROTHAY_PG_BIN
  ou C:\Program Files\PostgreSQL\16\bin.

.PARAMETER GtkBin
  Pasta com as DLLs do Pango (libpango-1.0-0.dll) para o WeasyPrint. Padrão: $env:NEUROTHAY_GTK_BIN,
  %LOCALAPPDATA%\NeuroThay\gtk\ucrt64\bin ou C:\msys64\ucrt64\bin; sem nenhuma, roda instalar-gtk.ps1.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\scripts\windows\iniciar-local.ps1
#>
param(
    [string]$PgBin = $(if ($env:NEUROTHAY_PG_BIN) { $env:NEUROTHAY_PG_BIN } else { 'C:\Program Files\PostgreSQL\16\bin' }),
    [string]$GtkBin = $env:NEUROTHAY_GTK_BIN,
    [int]$PgPorta = 55433,
    [switch]$SemNavegador
)
$ErrorActionPreference = 'Stop'

$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$base = Join-Path $env:LOCALAPPDATA 'NeuroThay'
$dados = Join-Path $base 'pgdata'
$arquivoPids = Join-Path $base 'processos.json'
New-Item -ItemType Directory -Force -Path $base | Out-Null

function Passo([string]$texto) { Write-Host "==> $texto" -ForegroundColor Cyan }
function Exigir([string]$caminho, [string]$oque) {
    if (-not (Test-Path $caminho)) { throw "$oque não encontrado em '$caminho'." }
}

# --- Ferramentas -------------------------------------------------------------------------
Exigir (Join-Path $PgBin 'postgres.exe') 'PostgreSQL 16 (use -PgBin ou NEUROTHAY_PG_BIN)'
$psql = Join-Path $PgBin 'psql.exe'
$extras = @((Join-Path $env:USERPROFILE '.local\bin'), (Join-Path $env:USERPROFILE '.local\tools\node'))
$env:Path = (($extras | Where-Object { Test-Path $_ }) -join ';') + ';' + $env:Path
foreach ($cmd in 'uv', 'npm.cmd') {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "Comando '$cmd' não encontrado no PATH." }
}

# --- Bibliotecas do WeasyPrint (PDF dos relatórios; docs/12_ambiente_local.md, seção 12.6) ---
$dll = 'libpango-1.0-0.dll'
if ($GtkBin) {
    Exigir (Join-Path $GtkBin $dll) "Pango ($dll) em -GtkBin/NEUROTHAY_GTK_BIN"
} else {
    $candidatas = @((Join-Path $base 'gtk\ucrt64\bin'), 'C:\msys64\ucrt64\bin', 'C:\msys64\mingw64\bin')
    $GtkBin = $candidatas | Where-Object { Test-Path (Join-Path $_ $dll) } | Select-Object -First 1
    if (-not $GtkBin) {
        Passo 'Baixando as bibliotecas do WeasyPrint para os PDFs (só na primeira vez, cerca de 45 MB)'
        try { & (Join-Path $PSScriptRoot 'instalar-gtk.ps1') -Destino (Join-Path $base 'gtk') }
        catch {
            throw ("Não foi possível baixar as bibliotecas do WeasyPrint ($_). Rode infra\scripts\windows\instalar-gtk.ps1 " +
                'com internet, ou instale o MSYS2 (pacote mingw-w64-ucrt-x86_64-pango) e informe a pasta bin em -GtkBin.')
        }
        $GtkBin = $candidatas[0]
    }
}
# Só o worker e os seeds geram PDF; a variável vale para os processos abertos daqui.
$env:WEASYPRINT_DLL_DIRECTORIES = $GtkBin

# --- PostgreSQL --------------------------------------------------------------------------
if (-not (Test-Path (Join-Path $dados 'PG_VERSION'))) {
    Passo "Criando o banco local em $dados (só na primeira vez)"
    & (Join-Path $PgBin 'initdb.exe') -D $dados -U postgres -A trust -E UTF8 --locale=C | Out-Null
}
$pronto = $false
try { & (Join-Path $PgBin 'pg_isready.exe') -h localhost -p $PgPorta -q; $pronto = ($LASTEXITCODE -eq 0) } catch { }
if (-not $pronto) {
    Passo "Ligando o PostgreSQL na porta $PgPorta"
    $pg = Start-Process -FilePath (Join-Path $PgBin 'postgres.exe') `
        -ArgumentList @('-D', "`"$dados`"", '-p', $PgPorta) -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        & (Join-Path $PgBin 'pg_isready.exe') -h localhost -p $PgPorta -q
        if ($LASTEXITCODE -eq 0) { $pronto = $true; break }
    }
    if (-not $pronto) { throw 'O PostgreSQL não respondeu em 30 segundos.' }
}

$existe = & $psql -h localhost -p $PgPorta -U postgres -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = 'neurothay'"
if ($existe -ne '1') {
    Passo 'Criando o banco neurothay'
    & $psql -h localhost -p $PgPorta -U postgres -d postgres -qc 'CREATE DATABASE neurothay' | Out-Null
}

# --- Variáveis da API (cluster local com autenticação "trust": sem senha) ----------------
$url = "localhost:$PgPorta/neurothay"
$env:NEUROTHAY_AMBIENTE = 'local'
$env:NEUROTHAY_BANCO_URL = "postgresql+psycopg://neurothay_api@$url"
$env:NEUROTHAY_BANCO_URL_AUTH = "postgresql+psycopg://neurothay_api_auth@$url"
$env:NEUROTHAY_BANCO_URL_PLATAFORMA = "postgresql+psycopg://neurothay_api_plataforma@$url"
$env:NEUROTHAY_BANCO_URL_MIGRACOES = "postgresql+psycopg://postgres@$url"
$env:NEUROTHAY_CORS_ORIGENS = 'http://localhost:3000'
$env:NEUROTHAY_FRONTEND_URL = 'http://localhost:3000'
$env:NEUROTHAY_EMAIL_MODO = 'log'   # sem Mailpit: o link do e-mail aparece na janela do worker

$backend = Join-Path $raiz 'backend'
$frontend = Join-Path $raiz 'frontend'

Passo 'Instalando dependências do backend (uv sync)'
Push-Location $backend
try {
    uv sync --locked --quiet
    Passo 'Aplicando migrações'
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Falha nas migrações.' }
} finally { Pop-Location }

Passo 'Criando os logins da aplicação (se ainda não existirem)'
$logins = @"
DO `$`$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'neurothay_api') THEN CREATE ROLE neurothay_api LOGIN IN ROLE neurothay_app; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'neurothay_api_auth') THEN CREATE ROLE neurothay_api_auth LOGIN IN ROLE neurothay_auth; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'neurothay_api_plataforma') THEN CREATE ROLE neurothay_api_plataforma LOGIN IN ROLE neurothay_plataforma; END IF;
END `$`$;
"@
& $psql -h localhost -p $PgPorta -U postgres -d neurothay -v ON_ERROR_STOP=1 -qc $logins | Out-Null

Passo 'Carregando os dados fictícios (seeds; nada muda se já existirem)'
Push-Location $backend
try {
    uv run python -m neurothay.seeds | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha nos seeds.' }
} finally { Pop-Location }

# --- Serviços, cada um na própria janela -------------------------------------------------
function Janela([string]$titulo, [string]$pasta, [string]$comando) {
    $script = "`$Host.UI.RawUI.WindowTitle = 'NeuroThay - $titulo'; Set-Location '$pasta'; $comando"
    return Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoExit', '-NoProfile', '-Command', $script) -PassThru
}

if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Passo 'Instalando dependências do frontend (npm ci; só na primeira vez)'
    Push-Location $frontend
    try { npm.cmd ci --no-audit --no-fund | Out-Null } finally { Pop-Location }
}
Passo 'Compilando o frontend (npm run build; leva cerca de 1 minuto)'
Push-Location $frontend
try {
    npm.cmd run build | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao compilar o frontend.' }
} finally { Pop-Location }

Passo 'Abrindo API, worker e frontend'
$api = Janela 'API (porta 8000)' $backend 'uv run uvicorn neurothay.main:criar_app --factory --port 8000 --loop asyncio:SelectorEventLoop'
$worker = Janela 'worker (e-mails e PDFs)' $backend 'uv run python -m neurothay.worker'
$web = Janela 'frontend (porta 3000)' $frontend 'npm.cmd run start'

@{ postgres_dados = $dados; postgres_bin = $PgBin; janelas = @($api.Id, $worker.Id, $web.Id) } |
    ConvertTo-Json | Set-Content -Encoding UTF8 $arquivoPids

Passo 'Esperando o frontend responder em http://localhost:3000'
for ($i = 0; $i -lt 120; $i++) {
    Start-Sleep -Seconds 2
    try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 'http://localhost:3000/login' | Out-Null; break } catch { }
}
if (-not $SemNavegador) { Start-Process 'http://localhost:3000/login' }

Write-Host ''
Write-Host 'NeuroThay no ar:' -ForegroundColor Green
Write-Host '  Site ........ http://localhost:3000/login'
Write-Host '  API ......... http://localhost:8000/v1/docs'
Write-Host '  Senha dos usuários de demonstração: NeuroThay-dev-2026!'
Write-Host '  Código de verificação: infra\scripts\windows\codigo-totp.ps1 <e-mail>'
Write-Host "  PDFs dos relatórios: $(Join-Path $base 'arquivos')"
Write-Host '  Para desligar: infra\scripts\windows\parar-local.ps1'
