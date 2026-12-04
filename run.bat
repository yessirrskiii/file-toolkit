@echo off
set "APP=%USERPROFILE%\miniforge3\envs\filetoolkit\Scripts\filetoolkit-gui.exe"
if not exist "%APP%" (
    echo File Toolkit is not installed. Follow the install steps in README.md.
    pause
    exit /b 1
)
start "" "%APP%"
