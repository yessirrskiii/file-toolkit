import sys

import pikepdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from filetoolkit.core import tesseract
from filetoolkit.core.base import Cancelled, ToolkitError
from filetoolkit.core.deps import DEPENDENCIES
from filetoolkit.core.pdfium import open_document, picture, text
from filetoolkit.operations.ocr import Ocr
from filetoolkit.operations.page_numbers import PageNumbers

pytestmark = pytest.mark.skipif(
    not DEPENDENCIES["tesseract"].installed(), reason="Tesseract isn't installed"
)
ENGLISH = {"language": "eng"}
LINES = ["The quick brown fox", "jumps over the lazy dog", "while nobody is looking", "at the old garden"]


@pytest.fixture
def make_scan(tmp_path):
    """Pages that are only pictures of text. Each can be turned, as the scanner or the PDF does."""

    def make(*pages: tuple[int, int]):  # turned in the picture, turned back by the PDF
        path = tmp_path / "scan.pdf"
        with pikepdf.new() as pdf:
            for turned, rotate in pages:
                image = Image.new("L", (1240, 1754), "white")
                font = ImageFont.truetype("arial.ttf", 60)
                ImageDraw.Draw(image).text((120, 150), "\n".join(LINES), "black", font, spacing=30)
                image = image.rotate(turned, expand=True)
                width, height = image.width * 0.48, image.height * 0.48
                page = pdf.add_blank_page(page_size=(width, height))
                stream = pdf.make_stream(
                    image.tobytes(),
                    Type=pikepdf.Name.XObject,
                    Subtype=pikepdf.Name.Image,
                    Width=image.width,
                    Height=image.height,
                    BitsPerComponent=8,
                    ColorSpace=pikepdf.Name.DeviceGray,
                )
                page.obj.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im=stream))
                page.obj.Contents = pdf.make_stream(f"q {width} 0 0 {height} 0 0 cm /Im Do Q".encode())
                page.obj.Rotate = rotate
            pdf.save(path)
        return path

    return make


def words(path, index=0):
    with open_document(path) as pdf:
        return " ".join(text(pdf, index).split())


# Rotating a picture by 90 turns it left, and /Rotate 90 turns the page right again.
@pytest.mark.parametrize("turned", [0, 90, 180, 270])
def test_text_is_found_in_the_right_place(make_scan, turned):
    path = make_scan((turned, turned))
    output = Ocr().execute([path], ENGLISH).outputs[0]
    assert output.name == "scan_ocr.pdf"
    assert words(output) == " ".join(LINES)

    with open_document(path) as before:  # one at a time: PDFium can't do two things at once
        looks = picture(before, 0, 1).tobytes()
    with open_document(output) as after:
        assert picture(after, 0, 1).tobytes() == looks
        page = after[0]
        search = page.get_textpage().search("garden")
        assert search.get_next()
        width, height = page.get_size()
        assert (round(width), round(height)) == (595, 842)


def test_sideways_scan(make_scan):
    assert "quick brown fox" in words(Ocr().execute([make_scan((90, 0))], ENGLISH).outputs[0])


def test_only_pages_without_text(make_scan):
    path = PageNumbers().execute([make_scan((0, 0), (0, 0))], {"pages": "1", "format": "n{page}"}).outputs[0]
    result = Ocr().execute([path], ENGLISH)
    assert result.message == "1 page(s) read."
    assert words(result.outputs[0], 0) == "n1"
    assert "lazy dog" in words(result.outputs[0], 1)
    with pytest.raises(ToolkitError, match="already has text"):
        Ocr().execute([path], ENGLISH | {"pages": "1"})
    assert "lazy dog" in words(Ocr().execute([path], ENGLISH | {"pages": "1", "force": True}).outputs[0])


@pytest.mark.parametrize("language", ["xyz", "eng+", "../eng"])
def test_missing_language(make_scan, language):
    with pytest.raises(ToolkitError, match="isn't installed"):
        Ocr().execute([make_scan((0, 0))], {"language": language})


def test_own_language_folder_comes_first(tmp_path, monkeypatch):
    assert tesseract.language_folder().parent.name == "Tesseract-OCR"
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)  # as in the packaged app
    (tmp_path / "tessdata").mkdir()
    assert tesseract.language_folder() == tmp_path / "tessdata"
    own = tesseract.app_folder() / "tessdata"
    own.mkdir()
    assert tesseract.language_folder() == own


def test_cancel(make_scan, tmp_path):
    path = make_scan((0, 0), (0, 0))

    def stop(fraction, message):
        if fraction:
            raise Cancelled

    with pytest.raises(Cancelled):
        Ocr().execute([path], ENGLISH, progress=stop)
    assert [file.name for file in tmp_path.iterdir()] == ["scan.pdf"]
