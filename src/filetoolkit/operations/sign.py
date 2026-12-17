from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any

from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.stamp import (
    FONT_SIZE,
    POSITIONS,
    Stamp,
    draw,
    draw_at,
    free_size,
    image_stamp,
    page_size,
    stack,
    text_stamp,
)

if TYPE_CHECKING:
    import pikepdf
    from PIL.Image import Image

POINTS_PER_CM = 72 / 2.54
TEXT_SIZE = 9  # points
NEARLY = 2  # points: rounding in the window must not make a signature at the edge fail


class Sign(Operation):
    id = "sign"
    name = "Sign"
    description = "Put a picture of your signature on the pages, with an optional line of text under it."
    category = "PDF"
    suffix = "_signed"
    requires = ("pikepdf", "pillow", "pillow-heif", "pypdfium2")
    placeable = True
    params = (
        Param("image", "file", "Picture of your signature: a scan, a photo or a PNG.", required=True),
        Param(
            "text",
            "text",
            "Text under the signature, such as your name. {date} becomes today's date.",
            default="",
        ),
        Param(
            "position",
            "choice",
            "Where to put it, unless you give a place below.",
            default="bottom-right",
            choices=tuple(name for name in POSITIONS if name != "center"),
        ),
        Param(
            "x",
            "float",
            "Exact place: cm from the left edge of the page to the signature. Give y too.",
            min=0,
            label="From left (cm)",
        ),
        Param(
            "y",
            "float",
            "Exact place: cm from the top edge of the page to the signature. Give x too.",
            min=0,
            label="From top (cm)",
        ),
        Param("width", "float", "Width of the signature in cm.", default=5.0, min=0.5, max=30),
        Param("pages", "pages", "Pages to sign, such as end or 1-end.", default="end"),
        Param(
            "clear_white",
            "bool",
            "Make the white paper around the signature see-through.",
            default=True,
            label="Remove white background",
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        exact = params["x"] is not None, params["y"] is not None
        if any(exact) and not all(exact):
            raise ToolkitError("Give both x and y, or neither.")

        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            stamp = make_stamp(pdf, params)
            indexes = sorted(set(parse_pages(params["pages"], len(pdf.pages))))
            for done, index in enumerate(indexes):
                progress(done / len(indexes), f"Page {index + 1}")
                page = pdf.pages[index]
                where = f"page {index + 1} of {path.name}"
                if all(exact):
                    left, top = params["x"] * POINTS_PER_CM, params["y"] * POINTS_PER_CM
                    width, height = page_size(page)
                    if left + stamp.width > width + NEARLY or top + stamp.height > height + NEARLY:
                        raise ToolkitError(
                            f"The signature goes past the edge of {where}. "
                            "Move it, or make it narrower."
                        )
                    draw_at(page, stamp, min(left, width - stamp.width), min(top, height - stamp.height))
                else:
                    free_width, free_height = free_size(page)
                    if stamp.width > free_width or stamp.height > free_height:
                        raise ToolkitError(
                            f"The signature doesn't fit on {where}. Make it narrower, or the text shorter."
                        )
                    draw(page, stamp, params["position"], 1)
            progress(1, "Saving")
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths)


def make_stamp(pdf: pikepdf.Pdf, params: dict[str, Any]) -> Stamp:
    """The signature, with its text under it, at its final size in points."""
    signature = image_stamp(pdf, Path(params["image"]), clear_white=params["clear_white"])
    parts = [(signature, params["width"] * POINTS_PER_CM / signature.width)]
    text = params["text"].replace("{date}", date.today().isoformat()).strip()
    if text:
        parts.append((text_stamp(pdf, text), TEXT_SIZE / FONT_SIZE))
    return stack(pdf, parts, gap=TEXT_SIZE / 3)


def preview(params: dict[str, Any], scale: float) -> Image:
    """A picture of the signature as it will look, with a see-through background.

    A scale of 1 means one pixel per point. params need image, text, width and clear_white."""
    import pikepdf

    from filetoolkit.core.pdfium import see_through_picture

    with pikepdf.new() as pdf:
        stamp = make_stamp(pdf, params)
        page = pdf.add_blank_page(page_size=(stamp.width, stamp.height))
        draw_at(page, stamp, 0, 0)
        data = BytesIO()
        pdf.save(data)
    return see_through_picture(data.getvalue(), scale)
