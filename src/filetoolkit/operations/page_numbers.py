from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.stamp import FONT_SIZE, POSITIONS, draw, text_stamp


class PageNumbers(Operation):
    id = "page-numbers"
    name = "Page numbers"
    description = "Write a number on each page."
    category = "PDF"
    suffix = "_numbered"
    requires = ("pikepdf", "pillow")
    params = (
        Param(
            "position",
            "choice",
            "Where to put the numbers.",
            default="bottom",
            choices=tuple(name for name in POSITIONS if name != "center"),
        ),
        Param(
            "format",
            "text",
            "{page} becomes the number and {total} the last number, as in: Page {page} of {total}",
            default="{page}",
        ),
        Param("start", "int", "The first number.", default=1, min=0),
        Param("size", "int", "Text size, from 4 to 72.", default=10, min=4, max=72),
        Param("pages", "pages", "Pages to number. 2-end skips the cover.", default="1-end"),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        if "{page}" not in params["format"]:
            raise ToolkitError("The format needs {page} where the number goes.")

        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            indexes = sorted(set(parse_pages(params["pages"], len(pdf.pages))))
            total = params["start"] + len(indexes) - 1
            for number, index in enumerate(indexes, params["start"]):
                progress((number - params["start"]) / len(indexes), f"Page {index + 1}")
                text = params["format"].replace("{page}", str(number)).replace("{total}", str(total))
                stamp = text_stamp(pdf, text)
                draw(pdf.pages[index], stamp, params["position"], params["size"] / FONT_SIZE)
            progress(1, "Saving")
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths)
