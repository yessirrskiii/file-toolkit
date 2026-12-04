from filetoolkit.core.base import FileKind, Operation, Param, Result
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.pdfium import open_document, picture


class PdfToImages(Operation):
    id = "pdf-to-images"
    name = "PDF to images"
    description = "Save each page as an image."
    category = "PDF"
    suffix = "_page"
    output_kind = FileKind.IMAGE
    requires = ("pikepdf", "pillow", "pypdfium2")
    params = (
        Param(
            "format",
            "choice",
            "png: sharp text. jpg: smaller files for pages with photos.",
            default="png",
            choices=("png", "jpg"),
        ),
        Param(
            "dpi",
            "int",
            "Resolution from 20 to 1200. Higher is sharper, with bigger files.",
            default=150,
            min=20,
            max=1200,
            label="DPI",
        ),
        Param("pages", "pages", "Pages to save, such as 1-3,5,8-end.", default="1-end"),
    )

    def run(self, inputs, params, output_dir, progress):
        path, dpi = inputs[0], params["dpi"]
        with open_pdf(path) as pdf:
            pages = sorted(set(parse_pages(params["pages"], len(pdf.pages))))
        with OutputFiles(output_dir) as out, open_document(path) as pdf:
            for done, index in enumerate(pages):
                progress(done / len(pages), f"Page {index + 1}")
                target = out.new(f"{path.stem}{self.suffix}_{index + 1}.{params['format']}")
                picture(pdf, index, dpi / 72).save(target, dpi=(dpi, dpi), quality=90)
        return Result(out.paths)
