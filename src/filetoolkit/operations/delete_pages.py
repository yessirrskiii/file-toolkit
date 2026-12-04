from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import copy_pages, open_pdf


class DeletePages(Operation):
    id = "delete-pages"
    name = "Delete pages"
    description = "Save a copy of a PDF without some of its pages."
    category = "PDF"
    suffix = "_trimmed"
    requires = ("pikepdf",)
    params = (Param("pages", "pages", "Pages to delete, such as 1-3,5,8-end.", required=True),)

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Copying the other pages")
            count = len(pdf.pages)
            unwanted = set(parse_pages(params["pages"], count))
            if len(unwanted) == count:
                raise ToolkitError(f"That would delete every page of {path.name}.")
            with copy_pages(pdf, [index for index in range(count) if index not in unwanted]) as copy:
                copy.save(out.new(f"{path.stem}{self.suffix}.pdf"))
        return Result(out.paths)
