import pikepdf
import pytest
from PIL import Image, ImageChops
from pikepdf import Dictionary, Name

from filetoolkit.core.base import ToolkitError
from filetoolkit.core.pdfium import open_document, picture, text
from filetoolkit.operations.page_numbers import PageNumbers
from filetoolkit.operations.watermark import Watermark
from filetoolkit.ui.widgets import FilePicker, OptionsForm
from test_window import app  # noqa: F401


def texts(path):
    with open_document(path) as pdf:
        return [text(pdf, index).strip() for index in range(len(pdf))]


def ink(path, index=0):
    """Return the page size and the box around everything that isn't white."""
    with open_document(path) as pdf:
        image = picture(pdf, index, 1)
    return image.size, ImageChops.difference(image, Image.new("RGB", image.size, "white")).getbbox()


@pytest.fixture
def logo(tmp_path):
    """Red on the left, transparent on the right."""
    path = tmp_path / "logo.png"
    image = Image.new("RGBA", (40, 20), (255, 0, 0, 255))
    image.paste((0, 0, 0, 0), (20, 0, 40, 20))
    image.save(path)
    return path


def test_page_numbers(make_pdf):
    path = make_pdf("a.pdf", [300, 300, 300])
    output = PageNumbers().execute([path]).outputs[0]
    assert output.name == "a_numbered.pdf"
    assert texts(output) == ["1", "2", "3"]
    params = {"pages": "2-end", "start": 5, "format": "Pagina {page} di {total} è"}
    assert texts(PageNumbers().execute([path], params).outputs[0]) == [
        "",
        "Pagina 5 di 6 è",
        "Pagina 6 di 6 è",
    ]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("inherited", [False, True])
def test_numbers_are_upright_in_the_right_corner(make_pdf, rotation, inherited):
    path = make_pdf("a.pdf", [400])
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        target = pdf.Root.Pages if inherited else pdf.pages[0].obj
        target.Rotate = rotation
        pdf.pages[0].obj.CropBox = [50, 100, 350, 480]
        pdf.save(path)
    output = PageNumbers().execute([path], {"position": "bottom-right", "format": "{page}lllllll"}).outputs[0]
    (width, height), (left, top, right, bottom) = ink(output)
    assert (width, height) == ((300, 380) if rotation % 180 == 0 else (380, 300))
    assert right - left > bottom - top  # readable from left to right
    assert 25 <= width - right <= 32
    assert 25 <= height - bottom <= 35


def test_existing_content_stays(make_pdf):
    """Pages often share their fonts and pictures, through the page tree or one common list."""
    path = make_pdf("a.pdf", [300, 300])
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        font = Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica)
        pdf.Root.Pages.Resources = Dictionary(Font=Dictionary(F1=font))
        for page in pdf.pages:
            if "/Resources" in page.obj:
                del page.obj.Resources
            # Moves everything and never moves it back, like many real pages
            page.obj.Contents = pdf.make_stream(b"2 0 0 2 50 50 cm BT /F1 20 Tf (Hello) Tj ET")
        pdf.save(path)
    output = PageNumbers().execute([path], {"position": "top"}).outputs[0]
    assert [sorted(page.split()) for page in texts(output)] == [["1", "Hello"], ["2", "Hello"]]
    assert 25 <= ink(output)[1][1] <= 35


def test_number_format_needs_the_number(make_pdf):
    with pytest.raises(ToolkitError, match="{page}"):
        PageNumbers().execute([make_pdf("a.pdf", [300])], {"format": "Page"})


def test_text_watermark(make_pdf):
    path = make_pdf("a.pdf", [400, 400])
    output = Watermark().execute([path], {"text": "DRAFT", "pages": "2"}).outputs[0]
    assert output.name == "a_watermarked.pdf"
    assert texts(output) == ["", "DRAFT"]
    (width, height), (left, top, right, bottom) = ink(output, 1)
    assert abs((left + right) - width) < 25 and abs((top + bottom) - height) < 25  # centred
    assert bottom - top > 150  # diagonal
    with open_document(output) as pdf:
        assert picture(pdf, 1, 1).convert("L").getextrema()[0] > 190  # see-through


def test_image_watermark(make_pdf, logo):
    params = {"image": str(logo), "position": "top-left", "size": 50, "opacity": 50}
    output = Watermark().execute([make_pdf("a.pdf", [456])], params).outputs[0]
    _, box = ink(output)
    assert all(abs(a - b) <= 1 for a, b in zip(box, (28, 28, 128, 128)))  # only the red half
    with open_document(output) as pdf:
        red, green, blue = picture(pdf, 0, 1).getpixel((60, 60))
    assert red == 255 and abs(green - 128) < 3 and abs(blue - 128) < 3


def test_watermark_mistakes(make_pdf, logo):
    path = make_pdf("a.pdf", [300])
    for params, error in (
        ({}, "either"),
        ({"text": "a", "image": str(logo)}, "either"),
        ({"text": "日本"}, "日"),
        ({"image": str(path)}, "a.pdf can't be used"),
        ({"image": "nope.png"}, "nope.png can't be used"),
    ):
        with pytest.raises(ToolkitError, match=error):
            Watermark().execute([path], params)


def test_window_file_field(app):  # noqa: F811
    form = OptionsForm(Watermark())
    field = form.fields["image"]
    assert isinstance(field, FilePicker)
    assert form.values()["image"] == ""
    field.path.setText('"C:\\my logo.png"')
    assert form.values()["image"] == "C:\\my logo.png"
