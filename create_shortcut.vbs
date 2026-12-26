Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
project = fso.GetParentFolderName(WScript.ScriptFullName)
desktop = shell.SpecialFolders("Desktop")
Set link = shell.CreateShortcut(desktop & "\URV Dev.lnk")
link.TargetPath = shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\wscript.exe"
link.Arguments = """" & project & "\start_urv_dev.vbs"""
link.WorkingDirectory = project
link.IconLocation = project & "\dev\assets\urv.ico"
link.Description = "Start the URV development app"
link.Save
