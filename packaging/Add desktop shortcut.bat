@echo off
rem Puts a File Toolkit shortcut on the desktop, pointing to this folder.
powershell -NoProfile -Command ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\File Toolkit.lnk');" ^
  "$s.TargetPath = '%~dp0File Toolkit.exe'; $s.WorkingDirectory = '%~dp0'; $s.Save()"
if errorlevel 1 (
    echo The shortcut couldn't be made.
    pause
    exit /b 1
)
echo Done: File Toolkit is on the desktop.
pause
