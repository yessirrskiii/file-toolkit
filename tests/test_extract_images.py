from io import BytesIO

import pikepdf
import pytest
from PIL import Image
from pikepdf import Dictionary, Name

from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.extract_images import ExtractImages


def jpeg():
    data = BytesIO()
    Image.linear_gradient("L").convert("RGB").save(data, "JPEG")
    return data.getvalue()


def add_image(pdf, data, size, space=Name.DeviceRGB, **keys):
    return pdf.make_stream(
        data,
        Type=Name.XObject,
        Subtype=Name.Image,
        Width=size[0],
        Height=size[1],
        BitsPerComponent=8,
        ColorSpace=space,
        **keys,
    )


def test_extract(tmp_path):
    """A JPEG used on two pages, a transparent image inside a form, and a broken one."""
    path = tmp_path / "a.pdf"
    with pikepdf.new() as pdf:
        photo = add_image(pdf, jpeg(), (256, 256), Filter=Name.DCTDecode)
        mask = add_image(pdf, bytes([0, 255]), (2, 1), Name.DeviceGray)
        logo = add_image(pdf, bytes([255, 0, 0] * 2), (2, 1), SMask=mask)
        broken = add_image(pdf, b"x", (9, 9), Filter=Name.JBIG2Decode)
        form = pdf.make_stream(
            b"/Im Do",
            Type=Name.XObject,
            Subtype=Name.Form,
            BBox=[0, 0, 1, 1],
            Resources=Dictionary(XObject=Dictionary(Im=logo)),
        )
        for images in ({"Im": photo}, {"Im": photo, "Form": form, "Bad": broken}):
            pdf.add_blank_page().obj.Resources = Dictionary(XObject=Dictionary(**images))
        pdf.save(path)

    result = ExtractImages().execute([path])
    assert [output.name for output in result.outputs] == ["a_image_1.jpg", "a_image_2.png"]
    assert result.outputs[0].read_bytes() == jpeg()
    with Image.open(result.outputs[1]) as image:
        assert [image.convert("RGBA").getpixel((x, 0))[3] for x in (0, 1)] == [0, 255]
    assert "1 couldn't be extracted" in result.message


def test_no_images(make_pdf):
    with pytest.raises(ToolkitError, match="no images"):
        ExtractImages().execute([make_pdf("a.pdf", [100])])
