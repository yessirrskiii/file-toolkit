"""Drawing text and pictures on top of existing pages."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, sin
from pathlib import Path
from typing import TYPE_CHECKING

from filetoolkit.core.base import ToolkitError
from filetoolkit.core.images import open_image

if TYPE_CHECKING:
    import pikepdf

MARGIN = 28  # points, about 1 cm
# How far right and up each position is, from 0 to 1
POSITIONS = {
    "center": (0.5, 0.5),
    "top-left": (0, 1),
    "top": (0.5, 1),
    "top-right": (1, 1),
    "bottom-left": (0, 0),
    "bottom": (0.5, 0),
    "bottom-right": (1, 0),
}
FONT_SIZE = 100
MAX_PIXELS = 2000  # longest side of a picture


@dataclass(frozen=True)
class Stamp:
    """Something to draw, stored once in the PDF and usable on many pages."""

    form: pikepdf.Object
    width: float
    height: float


def text_stamp(pdf: pikepdf.Pdf, text: str, opacity: float = 1) -> Stamp:
    """Text with a font size of FONT_SIZE."""
    from pikepdf import Dictionary, Name
    from PIL import ImageFont

    try:
        data = text.encode("cp1252")
    except UnicodeEncodeError as error:
        raise ToolkitError(f"The character '{text[error.start]}' can't be used here.") from None
    # PDF readers have Helvetica built in. Arial's letters are exactly as wide.
    width = ImageFont.truetype("arial.ttf", FONT_SIZE).getlength(text)
    font = Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica, Encoding=Name.WinAnsiEncoding
    )
    content = f"BT /F {FONT_SIZE} Tf 0 {0.21 * FONT_SIZE} Td <{data.hex()}> Tj ET"
    return _stamp(pdf, content, width, 0.93 * FONT_SIZE, opacity, Font=Dictionary(F=font))


def image_stamp(pdf: pikepdf.Pdf, path: Path, opacity: float = 1) -> Stamp:
    from pikepdf import Dictionary, Name
    from PIL import ImageOps

    try:
        with open_image(path) as source:
            picture = ImageOps.exif_transpose(source).convert("RGBA")
    except Exception as error:  # Pillow has many kinds of errors for bad images
        raise ToolkitError(f"{path.name} can't be used as an image: {error}") from error
    picture.thumbnail((MAX_PIXELS, MAX_PIXELS))

    def store(pixels, space, **keys):
        return pdf.make_stream(
            pixels.tobytes(),
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=picture.width,
            Height=picture.height,
            BitsPerComponent=8,
            ColorSpace=space,
            **keys,
        )

    mask = store(picture.getchannel("A"), Name.DeviceGray)
    image = store(picture.convert("RGB"), Name.DeviceRGB, SMask=mask)
    content = f"{picture.width} 0 0 {picture.height} 0 0 cm /Im Do"
    return _stamp(pdf, content, *picture.size, opacity, XObject=Dictionary(Im=image))


def _stamp(pdf, content: str, width: float, height: float, opacity: float, **resources) -> Stamp:
    from pikepdf import Dictionary, Name

    form = pdf.make_stream(
        f"/Opacity gs {content}".encode(),
        Type=Name.XObject,
        Subtype=Name.Form,
        BBox=[0, 0, width, height],
        Resources=Dictionary(ExtGState=Dictionary(Opacity=Dictionary(ca=opacity)), **resources),
    )
    return Stamp(form, width, height)


def free_size(page: pikepdf.Page) -> tuple[float, float]:
    """Width and height inside the margins, as the reader sees the page."""
    width, height = _size(page)
    return max(1, width - 2 * MARGIN), max(1, height - 2 * MARGIN)


def rotated_size(stamp: Stamp, angle: float) -> tuple[float, float]:
    across, up = abs(cos(radians(angle))), abs(sin(radians(angle)))
    return stamp.width * across + stamp.height * up, stamp.width * up + stamp.height * across


def draw(page: pikepdf.Page, stamp: Stamp, position: str, scale: float, angle: float = 0) -> None:
    """Draw a stamp the right way up, even if the page is rotated."""
    free_width, free_height = free_size(page)
    width, height = (side * scale for side in rotated_size(stamp, angle))
    across, up = POSITIONS[position]
    matrix = (
        _upright(page)
        .translated(
            MARGIN + (free_width - width) * across + width / 2,
            MARGIN + (free_height - height) * up + height / 2,
        )
        .rotated(angle)
        .scaled(scale, scale)
        .translated(-stamp.width / 2, -stamp.height / 2)
    )
    _add(page, stamp.form, matrix)


def cover(pdf: pikepdf.Pdf, page: pikepdf.Page, layer: pikepdf.Page) -> None:
    """Put a page of another PDF over the whole visible part of this one."""
    width, height = _size(page)
    layer_width, layer_height = _size(layer)
    form = pdf.copy_foreign(layer.as_form_xobject())
    _add(page, form, _upright(page).scaled(width / layer_width, height / layer_height))


def _upright(page) -> pikepdf.Matrix:
    """Puts (0, 0) at the bottom left of the page, as the reader sees it."""
    from pikepdf import Matrix

    left, bottom, right, top = _visible_box(page)
    return {
        0: Matrix(1, 0, 0, 1, left, bottom),
        90: Matrix(0, 1, -1, 0, right, bottom),
        180: Matrix(-1, 0, 0, -1, right, top),
        270: Matrix(0, -1, 1, 0, left, top),
    }[_rotation(page)]


def _add(page, form, matrix) -> None:
    from pikepdf import Name

    name = page.add_resource(form, Name.XObject)
    numbers = " ".join(f"{number:.5f}" for number in matrix.shorthand)
    page.contents_add(b"q\n", prepend=True)  # so that the page's own settings don't affect the stamp
    page.contents_add(f"\nQ q {numbers} cm {name} Do Q\n".encode())


def _size(page) -> tuple[float, float]:
    """Width and height as the reader sees the page."""
    left, bottom, right, top = _visible_box(page)
    size = right - left, top - bottom
    return size if _rotation(page) % 180 == 0 else size[::-1]


def _visible_box(page) -> tuple[float, float, float, float]:
    x1, y1, x2, y2 = (float(number) for number in page.cropbox)
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def _rotation(page) -> int:
    node = page.obj
    while node is not None:  # pages can inherit it
        if "/Rotate" in node:
            return int(node.Rotate) % 360
        node = node.get("/Parent")
    return 0
