# PDF Toolkit

A personal PDF app that runs locally, so files never leave the computer. It currently has a command line with one operation, merge. The desktop window comes next.

## Install

You need conda (Miniforge). In this folder, run:

```powershell
conda create -n pdftoolkit python=3.13 pip
conda run -n pdftoolkit pip install -e ".[dev]"
```

The environment lives outside this folder, so OneDrive doesn't sync it.

## Use

```powershell
conda activate pdftoolkit
pdftoolkit list
pdftoolkit merge first.pdf second.pdf
pdftoolkit merge --help
```

The result is saved next to the first file. Use `-o folder` to save it elsewhere. Existing files are never overwritten.

## Test

```powershell
conda run -n pdftoolkit python -m pytest
```

To add an operation, follow the steps in [CLAUDE.md](CLAUDE.md).
