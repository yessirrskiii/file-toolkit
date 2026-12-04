"""Optional tools that operations need, and how to check for them."""

import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.util import find_spec


@dataclass(frozen=True)
class Dependency:
    hint: str
    module: str | None = None  # a Python package
    command: str | None = None  # a program on PATH

    def installed(self) -> bool:
        if self.module and find_spec(self.module) is None:
            return False
        if self.command and shutil.which(self.command) is None:
            return False
        return True


DEPENDENCIES = {
    "pikepdf": Dependency(
        module="pikepdf",
        hint="To install pikepdf: conda run -n filetoolkit pip install pikepdf",
    ),
    "pillow": Dependency(
        module="PIL",
        hint="To install Pillow: conda run -n filetoolkit pip install pillow",
    ),
    "pillow-heif": Dependency(
        module="pillow_heif",
        hint="To install pillow-heif: conda run -n filetoolkit pip install pillow-heif",
    ),
    "pypdfium2": Dependency(
        module="pypdfium2",
        hint="To install pypdfium2: conda run -n filetoolkit pip install pypdfium2",
    ),
    "img2pdf": Dependency(
        module="img2pdf",
        hint="To install img2pdf: conda run -n filetoolkit pip install img2pdf",
    ),
    "ffmpeg": Dependency(
        command="ffmpeg",
        hint="To install FFmpeg: winget install --id Gyan.FFmpeg.Essentials. Then reopen the app.",
    ),
}


def missing(ids: Iterable[str]) -> list[Dependency]:
    return [DEPENDENCIES[id] for id in ids if not DEPENDENCIES[id].installed()]
