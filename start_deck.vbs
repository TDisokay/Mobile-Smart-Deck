Set objShell = CreateObject("Wscript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
projectDirectory = fso.GetParentFolderName(WScript.ScriptFullName)
objShell.CurrentDirectory = projectDirectory
Set startupLog = fso.OpenTextFile(projectDirectory & "\deck-startup.log", 8, True)
startupLog.WriteLine Now & " - Starting Smart Deck"
startupLog.Close
exitCode = objShell.Run(Chr(34) & projectDirectory & "\.venv\Scripts\python.exe" & Chr(34) & " " & Chr(34) & projectDirectory & "\launch_deck.py" & Chr(34), 0, True)
Set startupLog = fso.OpenTextFile(projectDirectory & "\deck-startup.log", 8, True)
startupLog.WriteLine Now & " - Launcher exited with code " & exitCode
startupLog.Close
WScript.Quit exitCode
