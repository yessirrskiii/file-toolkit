# File Toolkit

A Windows file app that runs locally, so files never leave the computer. It can compress, merge and split PDFs, extract, delete, rotate or reorder pages, and convert PDFs to and from images and text. It can also add passwords, watermarks, page numbers and a picture of your signature, and make scans searchable with OCR. Besides PDFs, it converts and compresses images and videos, and converts audio. Use it from a desktop window or the command line.

## Download

1. Download `FileToolkit-<version>.zip` from the [Releases](../../releases) page.
2. Unzip it anywhere, for example in `Documents`. Keep the files of the folder together.
3. Open `File Toolkit.exe`. To put it on the desktop, double-click `Add desktop shortcut.bat`.

The app isn't signed, so Windows may show "Windows protected your PC" the first time. Click **More info**, then **Run anyway**.

If instead it says that a file such as `zlib.dll` "is not designed to run on Windows or contains an error" (error `0xc0e90002`), the file isn't damaged: Windows 11's **Smart App Control** is blocking the app because it isn't signed. Smart App Control can't make an exception for one app, so the only way to run File Toolkit is to turn it off: Settings → Privacy & security → Windows Security → App & browser control → Smart App Control settings → Off. Windows usually can't turn it back on without a reset, so decide before you do it. Antivirus and SmartScreen keep working.

PDF and image tools work at once. Video and audio need FFmpeg, and OCR needs Tesseract. Install them in a terminal, then reopen the app:

```powershell
winget install --id Gyan.FFmpeg.Essentials
```

```powershell
winget install --id tesseract-ocr.tesseract
```

The OCR languages English and Italian are included. From the terminal, use `filetoolkit.exe` in the same folder:

```powershell
.\filetoolkit.exe list
```

Settings, saved options, pipelines and the log are in `%LOCALAPPDATA%\filetoolkit`. To uninstall, delete the folder and that one.

## Build from source

You need conda (Miniforge) in `%USERPROFILE%\miniforge3`. In this folder, run:

```powershell
conda create -n filetoolkit python=3.13 pip
```

```powershell
conda run -n filetoolkit pip install -e ".[dev]"
```

Install FFmpeg and Tesseract with winget, as above. For OCR, put the language files in `%LOCALAPPDATA%\filetoolkit\tessdata`: `ita.traineddata` from [tessdata_best](https://github.com/tesseract-ocr/tessdata_best), plus `eng.traineddata`, `osd.traineddata` and `pdf.ttf` from Tesseract's own `tessdata` folder.

To run the code as it is now, double-click `run.bat`, which uses the conda environment. From the terminal:

```powershell
conda activate filetoolkit
filetoolkit list
filetoolkit merge first.pdf second.pdf
filetoolkit compress report.pdf --preset screen
filetoolkit compress --help
```

The result is saved next to the first file. Use `-o folder` to save it elsewhere. Existing files are never overwritten.

## Package

To build the folder with `File Toolkit.exe` and `filetoolkit.exe`, you need PyInstaller and the OCR language files above, which are packaged with it:

```powershell
conda run -n filetoolkit pip install -e ".[package]"
```

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

```powershell
conda run -n filetoolkit python packaging\smoke_test.py
```

The folder and the zip for a release go to `%LOCALAPPDATA%\filetoolkit-build`. Close the app before building, because the build replaces the folder. The last command checks the packaged app without conda on PATH. FFmpeg and Tesseract aren't packaged.

## Test

```powershell
conda run -n filetoolkit python -m pytest
```

To add an operation, follow the steps in [CLAUDE.md](CLAUDE.md).

## Licence

GPL-3.0-or-later, see [LICENSE](LICENSE). The packaged app includes other programs under their own licences, listed in its `licenses` folder.
