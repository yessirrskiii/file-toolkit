"""Opening PDFs with clear error messages."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from pdftoolkit.core.base import ToolkitError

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
