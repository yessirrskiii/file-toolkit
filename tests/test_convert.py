import pikepdf
import pytest
from PIL import Image, ImageStat
from pikepdf import Dictionary, Name, PdfImage, String

from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.extract_text import ExtractText
from filetoolkit.operations.images_to_pdf import ImagesToPdf
from filetoolkit.operations.pdf_to_images import PdfToImages


@pytest.fixture
def text_pdf(tmp_path):
    """Three pages. The last one has a filled-in form field instead of text."""
    path = tmp_path / "text.pdf"
    with pikepdf.new() as pdf:
        font = Dictionary(
            Type=Name.Font,
            Subtype=Name.Type1,
            BaseFont=Name.Helvetica,
            Encoding=Name.WinAnsiEncoding,
        )
        fonts = Dictionary(Font=Dictionary(Helv=pdf.make_indirect(font)))
        for words in ("Perché no?", "Second page"):
            page = pdf.add_blank_page(page_size=(300, 200))
            page.obj.Resources = fonts
            page.obj.Contents = pdf.make_stream(
                b"BT /Helv 24 Tf 20 100 Td (" + words.encode("cp1252") + b") Tj ET"
            )
        page = pdf.add_blank_page(page_size=(300, 200))
        field = pdf.make_indirect(
            Dictionary(
                Type=Name.Annot,
                Subtype=Name.Widget,
                FT=Name.Tx,
                T=String("name"),
                V=String("Filled in"),
                DA=String("/Helv 24 Tf 0 g"),
                Rect=[20, 80, 280, 120],
                F=4,
            )
        )
        page.obj.Annots = [field]
        pdf.Root.AcroForm = Dictionary(
            Fields=[field], DR=fonts, DA=String("/Helv 24 Tf 0 g"), NeedAppearances=True
        )
        pdf.save(path)
    return path


def is_blank(path) -> bool:
    with Image.open(path) as image:
        return min(low for low, high in image.convert("RGB").getextrema()) > 250


def test_pdf_to_images(text_pdf):
    result = PdfToImages().execute([text_pdf], {"dpi": 144})
    assert [path.name for path in result.outputs] == [f"text_page_{n}.png" for n in (1, 2, 3)]
    for path in result.outputs:
        with Image.open(path) as image:
            assert image.size == (600, 400)
            assert round(image.info["dpi"][0]) == 144
        assert not is_blank(path)


def test_pdf_to_some_jpgs(text_pdf):
    result = PdfToImages().execute([text_pdf], {"format": "jpg", "pages": "2,2", "dpi": 72})
    assert [path.name for path in result.outputs] == ["text_page_2.jpg"]
    with Image.open(result.outputs[0]) as image:
        assert (image.format, image.size) == ("JPEG", (300, 200))


def test_extract_text(text_pdf):
    output = ExtractText().execute([text_pdf]).outputs[0]
    assert output.name == "text.txt"
    assert output.read_text(encoding="utf-8") == "Perché no?\n\nSecond page\n"


def test_extract_text_from_some_pages(text_pdf):
    output = ExtractText().execute([text_pdf], {"pages": "2"}).outputs[0]
    assert output.read_text(encoding="utf-8") == "Second page\n"


def test_extract_text_joins_hyphenated_words(text_pdf):
    with pikepdf.open(text_pdf, allow_overwriting_input=True) as pdf:
        lines = b"BT /Helv 24 Tf 20 100 Td (A trade-) Tj 0 -28 Td (mark here) Tj ET"
        pdf.pages[0].obj.Contents = pdf.make_stream(lines)
        pdf.save()
    output = ExtractText().execute([text_pdf], {"pages": "1"}).outputs[0]
    assert output.read_text(encoding="utf-8") == "A trademark here\n"


def test_extract_text_without_text(make_pdf):
    with pytest.raises(ToolkitError, match="needs OCR"):
        ExtractText().execute([make_pdf("scan.pdf", [100])])


@pytest.fixture
def images(tmp_path):
    wide, tall = tmp_path / "wide.jpg", tmp_path / "tall.png"
    Image.effect_noise((400, 200), 50).convert("RGB").save(wide)
    Image.new("RGBA", (100, 300), (255, 0, 0, 0)).save(tall)  # fully transparent red
    return [wide, tall]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, [(842, 595), (595, 842)]),
        ({"orientation": "portrait"}, [(595, 842), (595, 842)]),
        ({"orientation": "landscape", "size": "letter"}, [(792, 612), (792, 612)]),
        ({"size": "image"}, [(300, 150), (75, 225)]),  # 96 DPI
    ],
)
def test_images_to_pdf(images, params, expected):
    output = ImagesToPdf().execute(images, params).outputs[0]
    assert output.name == "wide.pdf"
    with pikepdf.open(output) as pdf:
        sizes = [tuple(round(float(side)) for side in page.mediabox[2:]) for page in pdf.pages]
        assert sizes == expected
        first, second = (next(iter(page.get_images().values())) for page in pdf.pages)
        assert first.read_raw_bytes() == images[0].read_bytes()  # the JPEG is stored unchanged
        assert ImageStat.Stat(PdfImage(second).as_pil_image().convert("L")).mean == [255]


def test_sideways_phone_photo(tmp_path):
    path = tmp_path / "phone.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # the camera was held upright, but the pixels are stored sideways
    Image.new("RGB", (400, 200), "blue").save(path, exif=exif)
    pdf = ImagesToPdf().execute([path]).outputs[0]
    image = PdfToImages().execute([pdf], {"dpi": 72}).outputs[0]
    with Image.open(image) as page:
        assert page.width < page.height


def test_bad_image(images, tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_text("not an image")
    with pytest.raises(ToolkitError, match="bad.png can't be used"):
        ImagesToPdf().execute([*images, bad])
