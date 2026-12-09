# =============================================================================
# _lib_build.ps1 - Biblioteca comum de build (dot-source pelos build_*.ps1)
# =============================================================================
# Nao execute este arquivo direto. Os scripts build_<maquina>.ps1 fazem:
#   . "$PSScriptRoot\_lib_build.ps1"
#   Build-Maquina "<maquina>"
#
# Compila no Windows com o PyInstaller e copia o .exe para build\<maquina>\,
# com a versao de shared\versao.py no nome ("ca150 v8.0.0.exe"). O exe de
# versao anterior na pasta e apagado. test_get_only fica sem versao.
# Velocidade: cada exe tem o proprio cache em build_cache\<nome> (fora do git),
# reaproveitado no build seguinte (sem --clean). Para compilar do zero, defina
# LEITOR_BUILD_LIMPO=1 antes (ex.: depois de trocar a versao do Python).
# Mantenha SOMENTE ASCII: o PowerShell 5.1 le UTF-8 sem BOM como ANSI e
# corrompe os acentos.
# =============================================================================

$ErrorActionPreference = "Stop"

function Get-ProjectRoot {
    # Raiz do leitor_hl7 (pai da pasta Comandos onde este arquivo esta).
    return (Split-Path -Parent $PSScriptRoot)
}

# Maquinas cujo PC ainda roda Windows 7. Python 3.9+ nao roda no Windows 7, entao
# estas compilam com Python 3.8.10 32-bit (roda no Windows 7, 8, 10 e 11, 32 e 64
# bits). As demais continuam com o Python do venv/PATH.
$MaquinasWin7 = @("urit8021")

$PythonWin7Versao = "3.8.10"
$PythonWin7Dir    = Join-Path $env:LOCALAPPDATA "leitor_hl7\python38-32"
$VenvWin7Dir      = Join-Path $env:LOCALAPPDATA "leitor_hl7\venv38-32"

function Get-Versao {
    # VERSAO = "X.Y.Z" de shared\versao.py (a mesma do log e do /health).
    $texto = Get-Content -Raw -Encoding UTF8 (Join-Path (Get-ProjectRoot) "shared\versao.py")
    if ($texto -match '(?m)^VERSAO\s*=\s*"(\d+\.\d+\.\d+)"') { return $Matches[1] }
    throw "VERSAO nao encontrada em shared\versao.py"
}

function Resolver-PythonWin7 {
    # Python portatil do pacote NuGet oficial "pythonx86": nao instala nada no
    # sistema nem mexe no Python do PATH. Fica no disco local (fora do \\wsl$).
    $base = Join-Path $PythonWin7Dir "tools\python.exe"
    if (-not (Test-Path $base)) {
        Write-Host "  Baixando Python $PythonWin7Versao 32-bit (build Windows 7)..." -ForegroundColor White
        New-Item -ItemType Directory -Path $PythonWin7Dir -Force | Out-Null
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $zip = Join-Path $PythonWin7Dir "pythonx86.$PythonWin7Versao.zip"
        Invoke-WebRequest "https://www.nuget.org/api/v2/package/pythonx86/$PythonWin7Versao" -OutFile $zip -UseBasicParsing
        Expand-Archive -Path $zip -DestinationPath $PythonWin7Dir -Force
        Remove-Item -Force $zip
        if (-not (Test-Path $base)) { throw "Python $PythonWin7Versao nao encontrado apos extrair o pacote." }
    }

    $venv = Join-Path $VenvWin7Dir "Scripts\python.exe"
    if (-not (Test-Path $venv)) {
        Write-Host "  Criando venv Windows 7 em $VenvWin7Dir..." -ForegroundColor White
        $r = Invoke-Nativo $base @("-m", "venv", $VenvWin7Dir)
        if ($r.Codigo -ne 0) { throw "Falha ao criar o venv Windows 7: $($r.Saida | Select-Object -Last 3)" }
    }

    # Sempre confere as dependencias fixadas (rapido quando ja estao instaladas).
    $req = Join-Path (Get-ProjectRoot) "requirements-win7.txt"
    $r = Invoke-Nativo $venv @("-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", $req)
    if ($r.Codigo -ne 0) {
        $r.Saida | Select-Object -Last 10 | ForEach-Object { Write-Host "       $_" -ForegroundColor DarkGray }
        throw "Falha ao instalar requirements-win7.txt no venv Windows 7."
    }
    return $venv
}

function Resolver-Python {
    param([string]$Nome = "")
    if ($MaquinasWin7 -contains $Nome.ToLower()) {
        Write-Host "  (${Nome}: build Windows 7, Python $PythonWin7Versao 32-bit)" -ForegroundColor DarkGray
        return Resolver-PythonWin7
    }
    $venv = Join-Path (Get-ProjectRoot) "venv\Scripts\python.exe"
    if (Test-Path $venv) { return $venv }
    $sis = Get-Command python -ErrorAction SilentlyContinue
    if (-not $sis) { throw "Python nao encontrado (nem venv, nem no PATH)." }
    Write-Host "  AVISO: venv nao encontrado; usando $($sis.Source)" -ForegroundColor Yellow
    return $sis.Source
}

function Invoke-Nativo {
    param([string]$Exe, [string[]]$Argumentos, [string]$LogPath = "")

    # PyInstaller escreve todo o progresso no stderr; com "Stop" o PowerShell 5.1
    # abortaria mesmo em caso de sucesso. Vale so dentro desta funcao.
    $ErrorActionPreference = "Continue"

    $codigo = 1
    $saida = @()
    try {
        $saida = @(& $Exe @Argumentos 2>&1 | ForEach-Object { "$_" })
        $codigo = $LASTEXITCODE
    } catch {
        $saida = @("$_")
    }
    if ($LogPath) { $saida | Out-File -FilePath $LogPath -Encoding UTF8 }
    return [pscustomobject]@{ Codigo = $codigo; Saida = $saida }
}

function Compilar {
    param([string]$Nome, [string]$SpecDir, [string]$DestDir, [bool]$VerificarImport = $true, [bool]$Versionar = $true)

    $python  = Resolver-Python $Nome
    $logDir  = Join-Path (Get-ProjectRoot) "build_logs"
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null

    $specPath = Join-Path $SpecDir "$Nome.spec"
    $cache    = Join-Path (Get-ProjectRoot) "build_cache\$Nome"
    $workDir  = Join-Path $cache "work"
    $distDir  = Join-Path $cache "dist"
    $exeDist  = Join-Path $distDir "$Nome.exe"
    $logPath  = Join-Path $logDir "$Nome.log"
    $inicio   = Get-Date

    Write-Host "  -> Compilando $Nome..." -ForegroundColor White -NoNewline

    if (-not (Test-Path $specPath)) {
        Write-Host " ERRO" -ForegroundColor Red
        throw "spec nao encontrado: $specPath"
    }

    # O PyInstaller compila mesmo faltando um modulo, e o exe quebra ao abrir.
    # Pulada em scripts que executam codigo ao importar (ex.: test_get_only, que
    # abre config_pkl.json no nivel do modulo).
    if ($VerificarImport) {
        Push-Location $SpecDir
        try {
            $imp = Invoke-Nativo $python @("-c", "import $Nome")
        } finally { Pop-Location }
        if ($imp.Codigo -ne 0) {
            Write-Host " ERRO" -ForegroundColor Red
            $imp.Saida | Select-Object -Last 5 | ForEach-Object { Write-Host "       $_" -ForegroundColor DarkGray }
            throw "$Nome nao importa: o exe quebraria ao abrir."
        }
    }

    # Exe de um build anterior em dist\ nao pode passar por exe novo.
    Remove-Item -Force -ErrorAction SilentlyContinue $exeDist

    $argumentos = @("-m", "PyInstaller", "--noconfirm", "--workpath", $workDir, "--distpath", $distDir, $specPath)
    if ($env:LEITOR_BUILD_LIMPO -eq "1") { $argumentos += "--clean" }

    # Roda a partir da pasta do spec, para o pathex=['..'] funcionar. Cache de
    # binarios proprio por exe: builds em paralelo nao disputam o mesmo.
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $cache "config"
    Push-Location $SpecDir
    try {
        $r = Invoke-Nativo $python $argumentos $logPath
    } finally {
        Pop-Location
        Remove-Item Env:\PYINSTALLER_CONFIG_DIR -ErrorAction SilentlyContinue
    }

    if ($r.Codigo -ne 0) {
        Write-Host " ERRO" -ForegroundColor Red
        $r.Saida | Select-Object -Last 15 | ForEach-Object { Write-Host "       $_" -ForegroundColor DarkGray }
        throw "PyInstaller saiu com codigo $($r.Codigo); ver $logPath"
    }
    if (-not (Test-Path $exeDist)) {
        Write-Host " ERRO" -ForegroundColor Red
        throw "exe nao encontrado apos o build; ver $logPath"
    }

    if (-not (Test-Path $DestDir)) { New-Item -ItemType Directory -Path $DestDir -Force | Out-Null }
    $nomeFinal = if ($Versionar) { "$Nome v$(Get-Versao).exe" } else { "$Nome.exe" }
    # Exe de versao anterior (ou sem versao) sai da pasta: so fica o da versao atual.
    # Se estiver aberto, o Windows recusa e o build para aqui com o erro.
    Get-ChildItem -Path $DestDir -Filter "*.exe" |
        Where-Object { $_.Name -match ("^" + [regex]::Escape($Nome) + "( v\d+\.\d+\.\d+)?\.exe$") -and $_.Name -ne $nomeFinal } |
        Remove-Item -Force
    Copy-Item -Path $exeDist -Destination (Join-Path $DestDir $nomeFinal) -Force

    # Sobras de builds antigos (antes do build_cache) na pasta do spec.
    foreach ($temp in @("dist", "build")) {
        $c = Join-Path $SpecDir $temp
        if (Test-Path $c) { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $c }
    }

    $segundos = [int]((Get-Date) - $inicio).TotalSeconds
    Write-Host " OK (${segundos}s)" -ForegroundColor Green
    Write-Host "       $(Join-Path $DestDir $nomeFinal)" -ForegroundColor DarkGray
}

function Build-Maquina {
    param([Parameter(Mandatory = $true)][string]$Nome)

    $root = Get-ProjectRoot

    # Nome do analisador -> pasta do spec. "leitor" e o leitor universal
    # (painel + todas as maquinas num exe so), em universal\ -> build\leitor.
    $mapa = @{
        "leitor"     = "universal"
        "bh5100"     = "bh5100"
        "ca150"      = "ca150"
        "coagmaster" = "Coagmaster"
        "mek7300"    = "mek7300"
        "pkl"        = "pkl"
        "urit5160"   = "urit-5160"
        "urit8021"   = "urit-8021"
        "vidas1600"  = "vidas1600"
    }

    $nome = $Nome.ToLower()

    # test_get_only: compila na pasta do pkl e vai para build\pkl. Sem verificar
    # o import, pois o script abre config_pkl.json ao ser importado.
    if ($nome -eq "test_get_only") {
        Compilar "test_get_only" (Join-Path $root "pkl") (Join-Path $root "build\pkl") -VerificarImport:$false -Versionar:$false
        return
    }

    if (-not $mapa.ContainsKey($nome)) {
        throw "Maquina desconhecida: '$Nome'. Validas: $(($mapa.Keys | Sort-Object) -join ', '), test_get_only"
    }

    # O .exe vai para a pasta que o back baixa (config/laboratory_machines.php), junto do JSON de apoio.
    # A Coagmaster fica em build\Coagmaster (C maiusculo): no WSL, "coagmaster" seria outra pasta.
    $pastaBuild = @{ "coagmaster" = "Coagmaster" }
    $destino = if ($pastaBuild.ContainsKey($nome)) { $pastaBuild[$nome] } else { $nome }
    Compilar $nome (Join-Path $root $mapa[$nome]) (Join-Path $root "build\$destino")
}
