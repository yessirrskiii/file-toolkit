import pikepdf
import pytest
from PIL import Image, ImageCms
from pillow_heif import register_heif_opener

from filetoolkit.core.base import Cancelled, ToolkitError
from filetoolkit.operations.compress_image import CompressImage
from filetoolkit.operations.convert_image import ConvertImage
from filetoolkit.operations.images_to_pdf import ImagesToPdf

register_heif_opener()
ORIENTATION, DATE, GPS = 0x0112, 0x0132, 0x8825
PROFILE = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def noise(size=(400, 200), mode="RGB"):
    return Image.effect_noise(size, 50).convert(mode)


@pytest.fixture
def photo(tmp_path):
    """A phone photo: stored sideways, with a date, a location and a colour profile."""
    exif = Image.Exif()
    exif[ORIENTATION] = 6
    exif[DATE] = "2026:12:04 10:00:00"
    exif[GPS] = {1: "N", 2: (45.0, 30.0, 0.0)}
    path = tmp_path / "photo.jpg"
    noise().save(path, exif=exif, icc_profile=PROFILE, quality=95)
    return path


@pytest.mark.parametrize("format", ["jpg", "png", "webp", "avif", "tiff", "bmp"])
def test_convert_to_each_format(photo, format):
    before = photo.read_bytes()
    output = ConvertImage().execute([photo], {"format": format}).outputs[0]
    assert output.name == ("photo (2).jpg" if format == "jpg" else f"photo.{format}")
    assert photo.read_bytes() == before
    with Image.open(output) as image:
        assert image.size == (200, 400)  # upright
        assert image.getexif().get(ORIENTATION, 1) == 1
        if format != "bmp":
            assert image.getexif()[DATE] == "2026:12:04 10:00:00"
            if format != "tiff":
                assert image.getexif().get_ifd(GPS)[2] == (45.0, 30.0, 0.0)
            assert image.info["icc_profile"] == PROFILE


@pytest.mark.parametrize("format", ["jpg", "png", "webp", "avif", "tiff", "bmp"])
@pytest.mark.parametrize("mode", ["1", "L", "LA", "P", "RGBA", "CMYK", "I;16"])
def test_convert_every_kind_of_picture(tmp_path, mode, format):
    path = tmp_path / ("in.tif" if mode == "CMYK" else "in.png")
    colour = {"I;16": 65535, "LA": (255, 255), "RGBA": (255,) * 4, "CMYK": (0,) * 4, "P": 0}.get(mode, 255)
    image = Image.new(mode, (40, 20), colour)
    if mode == "P":
        image.putpalette([255, 255, 255])
    image.save(path)
    output = ConvertImage().execute([path], {"format": format}).outputs[0]
    with Image.open(output) as image:
        if image.mode == "I;16":
            assert image.getpixel((5, 5)) == 65535
        else:
            assert min(image.convert("RGB").getpixel((5, 5))) >= 250


def test_16_bit_grey_keeps_its_brightness(tmp_path):
    path = tmp_path / "grey.png"
    Image.new("I;16", (40, 20), 32768).save(path)
    output = ConvertImage().execute([path]).outputs[0]
    with Image.open(output) as image:
        assert 125 <= image.convert("L").getpixel((5, 5)) <= 131


@pytest.mark.parametrize(("format", "expected"), [("jpg", 255), ("bmp", 255), ("webp", 0), ("tiff", 0)])
def test_transparency(tmp_path, format, expected):
    path = tmp_path / "logo.png"
    Image.new("RGBA", (40, 20), (255, 0, 0, 0)).save(path)
    output = ConvertImage().execute([path], {"format": format}).outputs[0]
    with Image.open(output) as image:
        assert image.convert("RGBA").getpixel((5, 5))[3 if expected == 0 else 1] == expected


def test_heic_photo(tmp_path):
    path = tmp_path / "IMG_1.HEIC"
    noise().save(path, format="HEIF")
    converted = ConvertImage().execute([path]).outputs[0]
    compressed = CompressImage().execute([path], {"quality": 10}).outputs[0]
    assert (converted.name, compressed.name) == ("IMG_1.jpg", "IMG_1_compressed.jpg")
    with Image.open(converted) as image:
        assert (image.format, image.size) == ("JPEG", (400, 200))
    pdf = ImagesToPdf().execute([path]).outputs[0]
    with pikepdf.open(pdf) as pdf:
        assert len(pdf.pages) == 1


def test_same_names_and_a_damaged_file(tmp_path, photo):
    other, bad = tmp_path / "photo.png", tmp_path / "bad.png"
    noise().save(other)
    bad.write_text("not an image")
    result = ConvertImage().execute([photo, bad, other], {"format": "webp"})
    assert [path.name for path in result.outputs] == ["photo.webp", "photo (2).webp"]
    with Image.open(result.outputs[0]) as first, Image.open(result.outputs[1]) as second:
        assert (first.size, second.size) == ((200, 400), (400, 200))
    assert "bad.png can't be used" in result.message


def test_only_damaged_files(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_text("not an image")
    with pytest.raises(ToolkitError, match="bad.png can't be used"):
        ConvertImage().execute([bad])
    assert list(tmp_path.iterdir()) == [bad]


def test_cancelling_saves_nothing(tmp_path, photo):
    def progress(fraction, message):
        if fraction > 0:
            raise Cancelled

    with pytest.raises(Cancelled):
        ConvertImage().execute([photo, photo], {"format": "png"}, progress=progress)
    assert list(tmp_path.iterdir()) == [photo]


def test_animation(tmp_path):
    path = tmp_path / "moving.webp"
    noise().save(path, save_all=True, append_images=[noise()])
    assert "only the first picture" in ConvertImage().execute([path]).message
    with pytest.raises(ToolkitError, match="animated"):
        CompressImage().execute([path])


def test_compress_and_resize(photo):
    result = CompressImage().execute([photo], {"max_side": 100})
    assert result.outputs[0].name == "photo_compressed.jpg"
    assert "smaller" in result.message
    with Image.open(result.outputs[0]) as image:
        assert image.size == (50, 100)


def test_compress_never_enlarges_or_saves_a_bigger_file(tmp_path):
    path = tmp_path / "small.jpg"
    noise().save(path, quality=20)
    result = CompressImage().execute([path], {"quality": 95, "max_side": 5000})
    assert result.outputs == []
    assert "small.jpg doesn't get smaller" in result.message
