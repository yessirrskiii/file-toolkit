from filetoolkit.core.base import Operation, Param, Result
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import copy_pages, open_pdf


class ExtractPages(Operation):
    id = "extract-pages"
    name = "Extract pages"
    description = "Save some pages as a new PDF, in the order you write them."
    category = "PDF"
    suffix = "_extracted"
    requires = ("pikepdf",)
    params = (Param("pages", "pages", "Pages to keep, such as 1-3,5,8-end.", required=True),)

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Copying pages")
            with copy_pages(pdf, parse_pages(params["pages"], len(pdf.pages))) as copy:
                copy.save(out.new(f"{path.stem}{self.suffix}.pdf"))
        return Result(out.paths)
