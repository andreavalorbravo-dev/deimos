# Crea «Deimos Web» y «Deimos CLI» en el escritorio.
$dir = $PSScriptRoot
$escritorio = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
$accesos = @(
    @{ Nombre = 'Deimos Web'; Destino = "$env:WINDIR\System32\wscript.exe"; Args = "`"$dir\Deimos-Web.vbs`""; Texto = 'Panel web de Deimos' },
    @{ Nombre = 'Deimos CLI'; Destino = "$dir\Deimos.bat"; Args = ''; Texto = 'Deimos en la terminal' }
)
foreach ($a in $accesos) {
    $l = $shell.CreateShortcut((Join-Path $escritorio "$($a.Nombre).lnk"))
    $l.TargetPath = $a.Destino
    $l.Arguments = $a.Args
    $l.WorkingDirectory = $dir
    $l.IconLocation = "$dir\deimos_logo.ico,0"
    $l.Description = $a.Texto
    $l.Save()
}
Write-Host 'Accesos directos creados en el escritorio: Deimos Web y Deimos CLI.' -ForegroundColor Green
