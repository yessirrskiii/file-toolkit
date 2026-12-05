"""Copy the licences of everything packaged with the app into a folder. Usage: licenses.py <folder>"""

import re
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

NOTES = """File Toolkit includes the programs below. Their licences are in this folder.

- Python: PSF License
- PySide6 and shiboken6 (Qt): LGPLv3
- pikepdf (with qpdf): MPL 2.0 and Apache 2.0
- pypdfium2 (with PDFium): Apache 2.0 and BSD
- Pillow: MIT-CMU
- pillow-heif (with libheif and its codecs): its Windows package is GPLv2. Sharing the app
  means following the GPLv2, including offering the source.
- img2pdf: LGPLv3
- Tesseract language files (eng, ita, osd, pdf.ttf): Apache 2.0
- The rest: see the files here.

FFmpeg and Tesseract are separate programs, installed on their own. They aren't included.
"""


def needed(name: str, seen: set[str]) -> None:
    """Add a package and everything it needs, as installed."""
    key = re.sub(r"[-_.]+", "-", name).lower()
    if key in seen:
        return
    try:
        found = distribution(name)
    except ImportError:
        return
    seen.add(key)
    for requirement in found.requires or []:
        if "extra ==" not in requirement:
            needed(re.split(r"[ ;<>=!~\[(]", requirement, maxsplit=1)[0], seen)


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Read me.txt").write_text(NOTES, encoding="utf-8")
    python = Path(sys.base_prefix) / "LICENSE_PYTHON.txt"  # conda's name for it
    shutil.copyfile(python if python.exists() else python.with_name("LICENSE.txt"), folder / "Python.txt")
    names: set[str] = set()
    needed("filetoolkit", names)
    names.discard("filetoolkit")
    for name in sorted(names):
        copied = 0
        for file in distribution(name).files or []:
            parts = [part.lower() for part in file.parts]
            if file.suffix in (".py", ".pyc") or "__pycache__" in parts:
                continue  # code, such as the packaging library's own "licenses" module
            in_folder = "licenses" in parts or "license" in parts  # one file per bundled part
            if in_folder or re.search(r"LICEN[CS]E|COPYING|NOTICE", file.name, re.IGNORECASE):
                copied += 1
                shutil.copyfile(file.locate(), folder / f"{name} - {file.name}")
        print(f"{name}: {copied} licence file(s)")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
