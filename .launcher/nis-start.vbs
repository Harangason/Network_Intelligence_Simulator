' Startet den NIS-Starter ohne sichtbares Konsolenfenster (wie ein normales Programm).
Option Explicit
Dim shell, fso, scriptDir, launcher
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
launcher = fso.BuildPath(scriptDir, "nis-launcher.ps1")
shell.CurrentDirectory = fso.GetParentFolderName(scriptDir)
On Error Resume Next
shell.Run "pwsh.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File """ & launcher & """", 0, False
If Err.Number <> 0 Then MsgBox "PowerShell 7 (pwsh.exe) wurde nicht gefunden. Bitte PowerShell 7 installieren.", vbCritical, "NIS"
