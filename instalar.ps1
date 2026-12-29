# Instalador de Deimos. Pregunta antes de descargar cada programa.
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
Set-Location $dir

function Confirm-Paso($texto) { (Read-Host "$texto (s/n)") -match '^\s*[sSyY]' }
function Update-Ruta {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}
function Find-Python {
    # Se ignora el alias de Microsoft Store, que no es un Python de verdad
    $candidatos = @()
    $candidatos += Get-Command python, python3 -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch 'WindowsApps' } | ForEach-Object Source
    $candidatos += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName
    foreach ($p in $candidatos) {
        $v = & $p -c "import sys; print(int(sys.version_info >= (3, 10) and sys.maxsize > 2**32))"
        if ($v -eq '1') { return $p }
    }
}
function Find-Ollama {
    $c = Get-Command ollama -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $p = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    if (Test-Path $p) { return $p }
}

Write-Host "`nInstalando Deimos en $dir`n" -ForegroundColor Cyan

# 1. Python
$python = Find-Python
if (-not $python) {
    Write-Host 'Deimos necesita Python 3.10 o posterior.'
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Confirm-Paso '¿Descargar e instalar Python 3.12 desde python.org?')) {
        winget install --id Python.Python.3.12 --exact --source winget --scope user
        Update-Ruta
        $python = Find-Python
    }
    if (-not $python) { Write-Host 'Instálalo desde https://www.python.org/downloads/ y vuelve a abrir Instalar.bat.' -ForegroundColor Yellow; exit 1 }
}
Write-Host "Python: $python"

# 2. Componentes, en una carpeta propia para no tocar el resto del PC
if (-not (Test-Path '.venv\Scripts\python.exe')) { & $python -m venv .venv }
Write-Host 'Descargando los componentes de Deimos. Tarda unos minutos.'
& .venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt
if ($LASTEXITCODE) {
    Remove-Item .venv -Recurse -Force
    Write-Host 'No se han podido instalar los componentes. Revisa la conexión y vuelve a probar.' -ForegroundColor Red
    exit 1
}

# 3. Accesos directos
& "$dir\accesos-directos.ps1"

# 4. Ollama y el modelo de IA
$ollama = Find-Ollama
if (-not $ollama) {
    Write-Host "`nPara conversar, Deimos usa Ollama, que ejecuta la IA en tu PC."
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Confirm-Paso '¿Descargar e instalar Ollama? Ocupa más de 1 GB')) {
        winget install --id Ollama.Ollama --exact --source winget
        Update-Ruta
        $ollama = Find-Ollama
    }
}
if ($ollama) {
    $modelo = if ($env:DEIMOS_MODEL) { $env:DEIMOS_MODEL } else { 'llama3.2' }
    $ErrorActionPreference = 'Continue'
    $lista = & $ollama list
    if (-not ($lista -match [regex]::Escape($modelo))) {
        if (Confirm-Paso "¿Descargar el modelo $modelo? Son unos 2 GB") { & $ollama pull $modelo }
    }
} else {
    Write-Host 'Puedes instalar Ollama más tarde desde https://ollama.com/download' -ForegroundColor Yellow
}
Write-Host "`nListo. Abre Deimos desde el escritorio." -ForegroundColor Green
