' Abre o Jarvis sem janela de terminal. Roda sempre o codigo mais novo da pasta.
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Environment("Process")("JARVIS_VBS") = WScript.ScriptFullName
q = Chr(34)
sh.Run "cmd /c " & q & q & pasta & "\jarvis_silencioso.cmd" & q & " --ilha" & q, 0, False
