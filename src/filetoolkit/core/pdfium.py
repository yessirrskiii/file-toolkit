"""Turning pages into pictures and text, with PDFium."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from filetoolkit.core.base import ToolkitError

if TYPE_CHECKING:
    from PIL.Image import Image
    from pypdfium2 import PdfDocument

# Deletes invisible characters. PDFium puts one where a word is hyphenated across two lines.
_CLEAN = dict.fromkeys(set(range(32)) - {ord("\t"), ord("\n")})
_lock = threading.Lock()  # PDFium can't do two things at once


@contextmanager
def open_document(path: Path) -> Iterator[PdfDocument]:
    import pypdfium2

    with _lock:
        try:
            pdf = pypdfium2.PdfDocument(path)
            try:
                pdf.init_forms()  # so that filled-in form fields are visible
                yield pdf
            finally:
                pdf.close()
        except pypdfium2.PdfiumError as error:
            raise ToolkitError(f"{path.name} can't be read: {error}") from error


def picture(pdf: PdfDocument, index: int, scale: float) -> Image:
    """Render a page. A scale of 1 means 72 DPI."""
    page = pdf[index]
    bitmap = page.render(scale=scale)
    image = bitmap.to_pil().convert("RGB").copy()
    bitmap.close()
    page.close()
    return image


def text(pdf: PdfDocument, index: int) -> str:
    page = pdf[index]
    textpage = page.get_textpage()
    content = textpage.get_text_bounded()
    textpage.close()
    page.close()
    return content.translate(_CLEAN)


def see_through_picture(data: bytes, scale: float) -> Image:
    """Render the first page of a PDF in memory, with a transparent background."""
    import pypdfium2

    with _lock:
        pdf = pypdfium2.PdfDocument(data)
        try:
            page = pdf[0]
            bitmap = page.render(scale=scale, fill_color=(255, 255, 255, 0))
            image = bitmap.to_pil().convert("RGBA").copy()
            bitmap.close()
            page.close()
        finally:
            pdf.close()
    return image


def thumbnail(path: Path, index: int, width: int, height: int) -> Image:
    """Render a page so that it fits in this size."""
    with open_document(path) as pdf:
        page_width, page_height = pdf.get_page_size(index)
        return picture(pdf, index, min(width / page_width, height / page_height))
