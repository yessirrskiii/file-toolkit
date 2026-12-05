# PyInstaller recipe: one folder with "File Toolkit.exe" (the window) and filetoolkit.exe (the terminal).
# Run it with build.ps1, which also passes the OCR language folder in TESSDATA.

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

HERE = Path(SPECPATH)
SOURCE = HERE.parent / "src" / "filetoolkit"
ICON = str(SOURCE / "ui" / "icon.ico")

# The tools are found while the app runs, so list them all here.
hidden = collect_submodules("filetoolkit.operations")
datas = [(ICON, "filetoolkit/ui"), (os.environ["TESSDATA"], "tessdata")]
# Not used, and big
excludes = ["tkinter", "unittest", "pytest", "PyInstaller", "setuptools"]


# Qt parts a window of plain widgets doesn't use: software OpenGL (20 MB), and translations of
# Qt's own texts, since the app is in English (7 MB)
unused = ("opengl32sw.dll", os.path.join("PySide6", "translations"))


def analysis(script):
    found = Analysis(
        [str(HERE / script)],
        pathex=[str(HERE.parent / "src")],
        hiddenimports=hidden,
        datas=datas,
        excludes=excludes,
    )
    found.binaries = [item for item in found.binaries if not any(part in item[0] for part in unused)]
    found.datas = [item for item in found.datas if not any(part in item[0] for part in unused)]
    return found


def program(found, name, console):
    return EXE(
        PYZ(found.pure),
        found.scripts,
        [],
        exclude_binaries=True,
        name=name,
        icon=ICON,
        console=console,
        upx=False,  # packed .exe files upset antivirus programs
    )


gui = analysis("gui.py")
cli = analysis("cli.py")
COLLECT(
    program(gui, "File Toolkit", console=False),
    gui.binaries,
    gui.datas,
    program(cli, "filetoolkit", console=True),
    cli.binaries,
    cli.datas,
    name="File Toolkit",
    upx=False,
)
