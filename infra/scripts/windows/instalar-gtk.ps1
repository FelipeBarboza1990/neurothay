<#
.SYNOPSIS
  Baixa as bibliotecas nativas do WeasyPrint (Pango, HarfBuzz, fontconfig...) para gerar os
  PDFs dos relatórios no Windows, sem administrador e sem instalar o MSYS2.

.DESCRIPTION
  O WeasyPrint (PDF dos relatórios, docs/05_arquitetura.md, seção 5.10) usa as DLLs do Pango.
  Este script lê o índice do repositório UCRT64 do MSYS2, resolve as dependências do pacote
  do Pango, baixa cada pacote (.pkg.tar.zst), confere o SHA-256 publicado no índice e extrai
  o que é usado em tempo de execução (DLLs e configuração do fontconfig) com o tar.exe do
  Windows (libarchive com zstd).
  Resultado: %LOCALAPPDATA%\NeuroThay\gtk\ucrt64\bin (cerca de 45 MB).

  O iniciar-local.ps1 chama este script sozinho quando não encontra as DLLs e aponta
  WEASYPRINT_DLL_DIRECTORIES para a pasta bin.

.PARAMETER Destino
  Pasta de instalação. Padrão: %LOCALAPPDATA%\NeuroThay\gtk.

.PARAMETER Forcar
  Reinstala mesmo que as DLLs já existam.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\scripts\windows\instalar-gtk.ps1
#>
param(
    [string]$Destino = (Join-Path $env:LOCALAPPDATA 'NeuroThay\gtk'),
    [string]$Repositorio = 'https://repo.msys2.org/mingw/ucrt64',
    [switch]$Forcar
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # o progresso do Invoke-WebRequest deixa o download lento

$prefixo = 'mingw-w64-ucrt-x86_64-'
$raizes = @("${prefixo}pango")
$bin = Join-Path $Destino 'ucrt64\bin'
if ((Test-Path (Join-Path $bin 'libpango-1.0-0.dll')) -and -not $Forcar) {
    Write-Host "Bibliotecas do WeasyPrint já instaladas em $bin"
    return
}

$tar = Join-Path $env:SystemRoot 'System32\tar.exe'
if (-not (Test-Path $tar)) { throw "tar.exe não encontrado em '$tar' (Windows 10 1803 ou mais novo)." }

$temp = Join-Path ([IO.Path]::GetTempPath()) ("neurothay-gtk-" + [guid]::NewGuid().ToString('N'))
$indice = Join-Path $temp 'indice'
$pacotes = Join-Path $temp 'pacotes'
$novo = "$Destino.novo"
New-Item -ItemType Directory -Force -Path $indice, $pacotes | Out-Null
try {
    Write-Host "==> Lendo o índice $Repositorio/ucrt64.db" -ForegroundColor Cyan
    $db = Join-Path $temp 'ucrt64.db'
    Invoke-WebRequest -UseBasicParsing -Uri "$Repositorio/ucrt64.db" -OutFile $db
    & $tar -xf $db -C $indice
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao extrair o índice do repositório.' }

    # Cada pacote tem um arquivo "desc" com seções %NOME% seguidas de valores, uma por linha.
    $porNome = @{}
    $fornece = @{}
    foreach ($desc in Get-ChildItem -Path $indice -Recurse -Filter desc) {
        $secoes = @{}
        $atual = $null
        foreach ($linha in [IO.File]::ReadAllLines($desc.FullName)) {
            if ($linha -match '^%(.+)%$') { $atual = $Matches[1]; $secoes[$atual] = @() }
            elseif ($linha -and $atual) { $secoes[$atual] += $linha }
        }
        $pacote = [pscustomobject]@{
            Nome      = $secoes['NAME'][0]
            Arquivo   = $secoes['FILENAME'][0]
            Sha256    = $secoes['SHA256SUM'][0]
            Depende   = @($secoes['DEPENDS'])
        }
        $porNome[$pacote.Nome] = $pacote
        foreach ($p in @($secoes['PROVIDES'])) { if ($p) { $fornece[($p -split '[<>=]')[0]] = $pacote.Nome } }
    }

    # Fecho transitivo das dependências (ignorando restrições de versão: o índice é coerente).
    $escolhidos = [ordered]@{}
    $fila = New-Object System.Collections.Queue
    $raizes | ForEach-Object { $fila.Enqueue($_) }
    while ($fila.Count -gt 0) {
        $nome = ($fila.Dequeue() -split '[<>=]')[0]
        if (-not $porNome.ContainsKey($nome) -and $fornece.ContainsKey($nome)) { $nome = $fornece[$nome] }
        if ($escolhidos.Contains($nome)) { continue }
        if (-not $porNome.ContainsKey($nome)) { throw "Pacote '$nome' não está no índice do repositório." }
        $escolhidos[$nome] = $porNome[$nome]
        foreach ($d in $porNome[$nome].Depende) { if ($d) { $fila.Enqueue($d) } }
    }

    Write-Host "==> Baixando $($escolhidos.Count) pacotes" -ForegroundColor Cyan
    if (Test-Path $novo) { Remove-Item -Recurse -Force $novo }
    New-Item -ItemType Directory -Force -Path $novo | Out-Null
    foreach ($pacote in $escolhidos.Values) {
        $arquivo = Join-Path $pacotes $pacote.Arquivo
        Write-Host "    $($pacote.Arquivo)"
        Invoke-WebRequest -UseBasicParsing -Uri "$Repositorio/$($pacote.Arquivo)" -OutFile $arquivo
        $hash = (Get-FileHash -Algorithm SHA256 -Path $arquivo).Hash.ToLowerInvariant()
        if ($hash -ne $pacote.Sha256) { throw "SHA-256 não confere em $($pacote.Arquivo)." }
        # Só o necessário em tempo de execução: DLLs (bin), configuração do fontconfig (etc e
        # share/fontconfig). Cabeçalhos, bibliotecas estáticas, traduções e manuais ficam de fora.
        & $tar -xf $arquivo -C $novo --exclude '.*' --exclude 'ucrt64/include' --exclude 'ucrt64/lib' `
            --exclude 'ucrt64/share/doc' --exclude 'ucrt64/share/man' --exclude 'ucrt64/share/locale' `
            --exclude 'ucrt64/share/gtk-doc' --exclude 'ucrt64/share/info'
        if ($LASTEXITCODE -ne 0) { throw "Falha ao extrair $($pacote.Arquivo)." }
    }
    if (-not (Test-Path (Join-Path $novo 'ucrt64\bin\libpango-1.0-0.dll'))) {
        throw 'A extração terminou sem libpango-1.0-0.dll.'
    }
    if (Test-Path $Destino) { Remove-Item -Recurse -Force $Destino }
    Move-Item $novo $Destino
    Write-Host "Bibliotecas do WeasyPrint instaladas em $bin" -ForegroundColor Green
} finally {
    Remove-Item -Recurse -Force $temp -ErrorAction SilentlyContinue
    if (Test-Path $novo) { Remove-Item -Recurse -Force $novo -ErrorAction SilentlyContinue }
}
