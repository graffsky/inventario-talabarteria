Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\GOKU\.gemini\antigravity\scratch\inventario-talabarteria"
WshShell.Run """C:\Users\GOKU\AppData\Local\Microsoft\WindowsApps\pythonw.exe"" server.py", 0, False