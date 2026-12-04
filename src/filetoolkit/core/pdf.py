"""Opening PDFs and copying their pages."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from filetoolkit.core.base import ToolkitError

if TYPE_CHECKING:
    import pikepdf


def open_pdf(path: Path) -> pikepdf.Pdf:
    import pikepdf

    try:
        return pikepdf.open(path)
    except pikepdf.PasswordError:
        raise ToolkitError(f"{path.name} is password-protected.") from None
    except pikepdf.PdfError as error:
        raise ToolkitError(f"{path.name} is damaged or not a PDF.") from error


def add_pages(target: pikepdf.Pdf, source: pikepdf.Pdf, indexes: list[int] | None = None) -> None:
    """Add pages (all by default) with their bookmarks, links and form fields."""
    target.add_pages_from(source, indexes)
    _remove_fields_without_page(target)


def copy_pages(source: pikepdf.Pdf, indexes: list[int]) -> pikepdf.Pdf:
    """Return a new PDF with only these pages, in this order, and nothing from the others."""
    import pikepdf

    copy = pikepdf.new()
    add_pages(copy, source, indexes)
    for key, value in source.docinfo.items():
        if isinstance(value, pikepdf.String):  # title, author and so on
            copy.docinfo[key] = value
    return copy


def _remove_fields_without_page(pdf: pikepdf.Pdf) -> None:
    """Form fields can be grouped across pages, and pikepdf copies the whole group for each page."""
    on_pages = {item.objgen for page in pdf.pages for item in page.obj.get("/Annots", [])}

    def clean(fields) -> None:
        for position in reversed(range(len(fields))):
            field = fields[position]
            if "/Kids" in field:
                clean(field.Kids)
                keep = len(field.Kids) > 0
            else:
                keep = field.objgen in on_pages
            if not keep:
                del fields[position]

    form = pdf.Root.get("/AcroForm", {})
    for key in ("/Fields", "/CO"):  # CO is the order of calculations
        if key in form:
            clean(form[key])
