"""Runs Tesseract, the program that reads text in pictures."""

import logging
import os
import subprocess
import tempfile
from pathlib import Path

from filetoolkit.core.app_files import app_folder
from filetoolkit.core.base import ToolkitError
from filetoolkit.core.deps import DEPENDENCIES
from filetoolkit.core.ffmpeg import NO_WINDOW


def language_folder() -> Path:
    """The app's own folder, or Tesseract's if that doesn't exist. Adding to the latter needs an admin."""
    own = app_folder() / "tessdata"
    return own if own.is_dir() else Path(DEPENDENCIES["tesseract"].program()).parent / "tessdata"


def check_languages(languages: str) -> None:
    for language in languages.split("+"):
        if not language.isidentifier() or not (language_folder() / f"{language}.traineddata").is_file():
            raise ToolkitError(f"The language '{language}' isn't installed. See OCR in the Features note.")


def text_layer(image, dpi: float, languages: str) -> bytes:
    """Return a one-page PDF with the picture's text, invisible and in the right places."""
    with tempfile.TemporaryDirectory(prefix="filetoolkit-") as folder:
        source, target = Path(folder, "page.png"), Path(folder, "text")
        image.save(source, compress_level=1)
        command = [DEPENDENCIES["tesseract"].program(), str(source), str(target)]
        command += ["--tessdata-dir", str(language_folder()), "-l", languages, "--dpi", str(round(dpi))]
        command += ["--psm", "1", "-c", "tessedit_create_pdf=1", "-c", "textonly_pdf=1"]
        done = subprocess.run(
            command,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
            env=os.environ | {"OMP_THREAD_LIMIT": "1"},  # several pages are read at the same time
        )
        result = target.with_suffix(".pdf")
        if done.returncode or not result.exists():
            logging.info("Tesseract: %s", done.stderr.decode("utf-8", "replace")[-5000:])
            raise ToolkitError("A page can't be read. The log file has the details.")
        return result.read_bytes()
