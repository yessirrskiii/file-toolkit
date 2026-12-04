import pikepdf
import pytest
from PIL import Image, ImageChops, ImageStat
from pikepdf import Name, PdfImage

from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.compress import Compress


def photo(size=(1200, 800)):
    """A smooth colour picture with some grain, like a photo."""
    grain = Image.effect_noise(size, 12)
    across = Image.linear_gradient("L").resize(size)
    return Image.merge("RGB", (across, grain, across.transpose(Image.Transpose.ROTATE_180)))


@pytest.fixture
def make_image_pdf(tmp_path):
    """One page showing one uncompressed picture, drawn with the given page content."""

    def make(content: str, picture=None, encryption=False, **image_keys):
        picture = picture or photo()
        path = tmp_path / "photo.pdf"
        with pikepdf.new() as pdf:
            page = pdf.add_blank_page(page_size=(600, 600))
            image = pdf.make_stream(
                picture.tobytes(),
                Type=Name.XObject,
                Subtype=Name.Image,
                Width=picture.width,
                Height=picture.height,
                BitsPerComponent=8,
                ColorSpace=Name.DeviceRGB if picture.mode == "RGB" else Name.DeviceGray,
                **image_keys,
            )
            form = pdf.make_stream(
                b"q 0.5 0 0 0.5 0 0 cm /Im Do Q",
                Type=Name.XObject,
                Subtype=Name.Form,
                BBox=[0, 0, 1, 1],
                Resources=pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im=image)),
            )
            page.obj.Resources = pikepdf.Dictionary(
                XObject=pikepdf.Dictionary(Im=image, Form=form)
            )
            page.obj.Contents = pdf.make_stream(content.encode())
            pdf.save(path, encryption=encryption)
        return path

    return make


def read_image(path):
    with pikepdf.open(path) as pdf:
        return PdfImage(pdf.pages[0].obj.Resources.XObject.Im).as_pil_image().copy()


# The picture is 1200 x 800 pixels. At 72 DPI, one point on the page is one pixel.
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("q 300 0 0 200 0 0 cm /Im Do Q", (300, 200)),
        ("q 0 300 -200 0 300 0 cm /Im Do Q", (300, 200)),  # rotated
        ("q 300 0 0 200 0 0 cm /Im Do Q q 600 0 0 400 0 0 cm /Im Do Q", (600, 400)),  # used twice
        ("q 600 0 0 400 0 0 cm /Form Do Q", (300, 200)),  # drawn inside a half-size form
    ],
)
def test_resolution_follows_the_size_on_the_page(make_image_pdf, content, expected):
    path = make_image_pdf(content)
    before = path.read_bytes()

    result = Compress().execute([path], {"preset": "screen"})

    assert result.outputs[0].name == "photo_compressed.pdf"
    assert "smaller" in result.message
    assert result.outputs[0].stat().st_size < len(before) / 5
    assert path.read_bytes() == before
    small = read_image(result.outputs[0])
    assert small.size == expected
    difference = ImageChops.difference(small, photo().resize(expected))
    assert max(ImageStat.Stat(difference).mean) < 12


def test_custom_dpi_replaces_the_preset(make_image_pdf):
    path = make_image_pdf("q 300 0 0 200 0 0 cm /Im Do Q")
    result = Compress().execute([path], {"preset": "screen", "dpi": 144})
    assert read_image(result.outputs[0]).size == (600, 400)


def test_never_enlarges_images(make_image_pdf):
    path = make_image_pdf("q 600 0 0 400 0 0 cm /Im Do Q", photo((300, 200)))
    result = Compress().execute([path], {"preset": "printer"})
    assert read_image(result.outputs[0]).size == (300, 200)


def test_leaves_colour_key_images_alone(make_image_pdf):
    path = make_image_pdf("q 300 0 0 200 0 0 cm /Im Do Q", Mask=[0, 1, 0, 1, 0, 1])
    result = Compress().execute([path], {"preset": "screen"})
    for output in result.outputs:
        assert read_image(output).size == (1200, 800)


def test_saves_nothing_if_not_smaller(make_pdf, tmp_path):
    path = make_pdf("plain.pdf", [100])
    once = Compress().execute([path], output_dir=tmp_path / "out")
    again = Compress().execute(once.outputs or [path], output_dir=tmp_path / "out2")
    assert again.outputs == []
    assert "No file saved" in again.message
    assert list((tmp_path / "out2").iterdir()) == []


def test_keeps_restrictions(make_image_pdf):
    locked = pikepdf.Encryption(owner="test", user="", allow=pikepdf.Permissions(extract=False))
    path = make_image_pdf("q 300 0 0 200 0 0 cm /Im Do Q", encryption=locked)
    result = Compress().execute([path])
    with pikepdf.open(result.outputs[0]) as pdf:
        assert pdf.is_encrypted
        assert not pdf.allow.extract


def test_password_protected_input(make_pdf):
    with pytest.raises(ToolkitError, match="password-protected"):
        Compress().execute([make_pdf("secret.pdf", [100], password="test")])
