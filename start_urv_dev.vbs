Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
project = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = project & "\dev"
shell.Run """" & project & "\dev\.venv\Scripts\python.exe"" ""desktop_app.py""", 0, False
