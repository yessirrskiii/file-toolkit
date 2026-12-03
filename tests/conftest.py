from pathlib import Path

import pikepdf
import pytest


@pytest.fixture
def make_pdf(tmp_path):
    """Create a sample PDF. Each page gets its own width, so tests can tell pages apart."""

    def make(name: str, widths: list[int], password: str | None = None) -> Path:
        path = tmp_path / name
        with pikepdf.new() as pdf:
            for width in widths:
                pdf.add_blank_page(page_size=(width, 500))
            encryption = pikepdf.Encryption(user=password, owner=password) if password else False
            pdf.save(path, encryption=encryption)
        return path

    return make


@pytest.fixture
def page_widths():
    def read(path: Path) -> list[int]:
        with pikepdf.open(path) as pdf:
            return [int(page.mediabox[2]) for page in pdf.pages]

    return read
