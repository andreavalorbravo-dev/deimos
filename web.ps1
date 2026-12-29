# Arranca el panel web (o reutiliza el que ya esté abierto) y abre el navegador.
param([switch]$Detener)
$dir = $PSScriptRoot
# Con la dirección numérica: «localhost» puede tardar más de 2 segundos en Windows
$url = 'http://127.0.0.1:8000/'
$pyw = Join-Path $dir '.venv\Scripts\pythonw.exe'
$main = Join-Path $dir 'main.py'

function Get-DeimosProcess {
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine.Contains($main) }
}
function Test-Panel {
    try {
        $peticion = [Net.HttpWebRequest]::Create($url)
        $peticion.Proxy = $null
        $peticion.Timeout = 5000
        $respuesta = $peticion.GetResponse()
        try { (New-Object IO.StreamReader($respuesta.GetResponseStream())).ReadToEnd() -match '<title>Deimos' }
        finally { $respuesta.Close() }
    } catch { $false }
}
function Show-Aviso($texto) {
    (New-Object -ComObject WScript.Shell).Popup($texto, 0, 'Deimos', 48) | Out-Null
}

if ($Detener) {
    Get-DeimosProcess | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    exit
}
if (-not (Test-Panel)) {
    # Si quedó un Deimos colgado, se cierra. Si es reciente, es que aún está arrancando y se espera
    Get-DeimosProcess | Where-Object { $_.CreationDate -lt (Get-Date).AddSeconds(-60) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    $arrancando = Get-DeimosProcess
    if (-not $arrancando -and (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
        Show-Aviso 'Otro programa usa el puerto 8000. Cámbialo en config.py y en web.ps1.'
        exit 1
    }
    $env:PYTHONIOENCODING = 'utf-8'
    New-Item -ItemType Directory -Force (Join-Path $dir 'data') | Out-Null
    if (-not $arrancando) {
        Start-Process $pyw -ArgumentList "`"$main`"", '--web' -WorkingDirectory $dir -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $dir 'data\web.log') -RedirectStandardError (Join-Path $dir 'data\web-errores.log')
    }
    $fin = (Get-Date).AddSeconds(60)
    while (-not (Test-Panel)) {
        if ((Get-Date) -gt $fin) { Show-Aviso 'Deimos no ha arrancado. Mira data\web-errores.log.'; exit 1 }
        Start-Sleep -Milliseconds 500
    }
}
Start-Process $url
