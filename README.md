# PDF Toolkit

A personal PDF app that runs locally, so files never leave the computer. It can compress, merge and split PDFs, extract, delete, rotate or reorder pages, and convert to and from images and text, from a desktop window or the command line.

## Install

You need conda (Miniforge). In this folder, run:

```powershell
conda create -n pdftoolkit python=3.13 pip
conda run -n pdftoolkit pip install -e ".[dev]"
```

The environment lives outside this folder, so OneDrive doesn't sync it.

## Use

Double-click `run.bat` in this folder, or open **PDF Toolkit** from the desktop. The desktop shortcut points to `pdftoolkit-gui.exe` in the environment's `Scripts` folder.

From the terminal:

```powershell
conda activate pdftoolkit
pdftoolkit list
pdftoolkit merge first.pdf second.pdf
pdftoolkit compress report.pdf --preset screen
pdftoolkit compress --help
```

The result is saved next to the first file. Use `-o folder` to save it elsewhere. Existing files are never overwritten.

## Test

```powershell
conda run -n pdftoolkit python -m pytest
```

To add an operation, follow the steps in [CLAUDE.md](CLAUDE.md).
