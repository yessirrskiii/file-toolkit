# File Toolkit

A personal file app that runs locally, so files never leave the computer. It can compress, merge and split PDFs, extract, delete, rotate or reorder pages, and convert PDFs to and from images and text. It can also add passwords, watermarks and page numbers, and make scans searchable with OCR. Besides PDFs, it converts and compresses images and videos, and converts audio. Use it from a desktop window or the command line.

## Install

You need conda (Miniforge). In this folder, run:

```powershell
conda create -n filetoolkit python=3.13 pip
conda run -n filetoolkit pip install -e ".[dev]"
```

For video and audio, also install FFmpeg, then reopen the terminal and the app:

```powershell
winget install --id Gyan.FFmpeg.Essentials
```

For OCR, install Tesseract. Then put the language files in `%LOCALAPPDATA%\filetoolkit\tessdata`: `ita.traineddata` from [tessdata_best](https://github.com/tesseract-ocr/tessdata_best), plus `eng.traineddata`, `osd.traineddata` and `pdf.ttf` from Tesseract's own `tessdata` folder.

```powershell
winget install --id tesseract-ocr.tesseract
```

The environment lives outside this folder, so OneDrive doesn't sync it.

## Use

Double-click `run.bat` in this folder, or open **File Toolkit** from the desktop. The desktop shortcut points to `filetoolkit-gui.exe` in the environment's `Scripts` folder.

From the terminal:

```powershell
conda activate filetoolkit
filetoolkit list
filetoolkit merge first.pdf second.pdf
filetoolkit compress report.pdf --preset screen
filetoolkit compress --help
```

The result is saved next to the first file. Use `-o folder` to save it elsewhere. Existing files are never overwritten.

## Package

To use the app on a PC without conda, build a folder with `File Toolkit.exe` and `filetoolkit.exe`. It needs PyInstaller, and the OCR language files in `%LOCALAPPDATA%\filetoolkit\tessdata`, which are packaged with it:

```powershell
conda run -n filetoolkit pip install -e ".[package]"
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
conda run -n filetoolkit python packaging\smoke_test.py
```

The folder and a zip go to `%LOCALAPPDATA%\filetoolkit-build`, outside OneDrive. The last command checks the packaged app without conda on PATH. FFmpeg and Tesseract aren't packaged: the other PC installs them with winget, as above.

## Test

```powershell
conda run -n filetoolkit python -m pytest
```

To add an operation, follow the steps in [CLAUDE.md](CLAUDE.md).
