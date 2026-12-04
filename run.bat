@echo off
set "APP=%USERPROFILE%\miniforge3\envs\pdftoolkit\Scripts\pdftoolkit-gui.exe"
if not exist "%APP%" (
    echo PDF Toolkit is not installed. Follow the install steps in README.md.
    pause
    exit /b 1
)
start "" "%APP%"
