from math import atan2, degrees
from pathlib import Path

from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.stamp import POSITIONS, draw, free_size, image_stamp, rotated_size, text_stamp


class Watermark(Operation):
    id = "watermark"
    name = "Watermark"
    description = "Put a see-through text or image on the pages."
    category = "PDF"
    suffix = "_watermarked"
    requires = ("pikepdf", "pillow", "pillow-heif")
    params = (
        Param("text", "text", "Text to show, such as DRAFT."),
        Param("image", "file", "Image to show instead of a text, such as a logo."),
        Param(
            "position",
            "choice",
            "Where to put it. diagonal: from corner to corner.",
            default="diagonal",
            choices=("diagonal", *POSITIONS),
        ),
        Param("size", "int", "Percent of the page to fill, from 1 to 100.", default=70, min=1, max=100),
        Param(
            "opacity", "int", "From 1 (nearly invisible) to 100 (solid).", default=20, min=1, max=100
        ),
        Param("pages", "pages", "Pages to mark, such as 1-3,5,8-end.", default="1-end"),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        if bool(params["text"]) == bool(params["image"]):
            raise ToolkitError("Give either a text or an image.")
        opacity = params["opacity"] / 100
        diagonal = params["position"] == "diagonal"
        position = "center" if diagonal else params["position"]

        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            if params["text"]:
                stamp = text_stamp(pdf, params["text"], opacity)
            else:
                stamp = image_stamp(pdf, Path(params["image"]), opacity)
            indexes = sorted(set(parse_pages(params["pages"], len(pdf.pages))))
            for done, index in enumerate(indexes):
                progress(done / len(indexes), f"Page {index + 1}")
                page = pdf.pages[index]
                free_width, free_height = free_size(page)
                angle = degrees(atan2(free_height, free_width)) if diagonal else 0
                width, height = rotated_size(stamp, angle)
                scale = min(free_width / width, free_height / height) * params["size"] / 100
                draw(page, stamp, position, scale, angle)
            progress(1, "Saving")
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths)
