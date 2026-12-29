' Abre el panel web de Deimos sin ventana de consola.
Option Explicit
Dim shell, fso, dir
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
If fso.FileExists(dir & "\.venv\Scripts\pythonw.exe") Then
  shell.Run "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & dir & "\web.ps1""", 0, False
Else
  MsgBox "Deimos todavia no esta instalado en este PC. Se abre el instalador.", 64, "Deimos"
  shell.Run """" & dir & "\Instalar.bat""", 1, False
End If
