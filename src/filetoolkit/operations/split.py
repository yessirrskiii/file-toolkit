from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_ranges
from filetoolkit.core.pdf import copy_pages, open_pdf


class Split(Operation):
    id = "split"
    name = "Split"
    description = "Split a PDF into several files. Without options, every page becomes a file."
    category = "PDF"
    suffix = "_pages"
    requires = ("pikepdf",)
    params = (
        Param("ranges", "pages", "One file for each part between commas, such as 1-3,5,8-end."),
        Param("every", "int", "Or start a new file every this many pages.", min=1),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        if params["ranges"] and params["every"]:
            raise ToolkitError("Use either 'ranges' or 'every', not both.")

        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            count = len(pdf.pages)
            if params["ranges"]:
                parts = parse_ranges(params["ranges"], count)
            else:
                size = params["every"] or 1
                parts = [range(start, min(start + size, count)) for start in range(0, count, size)]
            parts = list(dict.fromkeys(tuple(part) for part in parts))  # no identical files

            for index, part in enumerate(parts):
                progress(index / len(parts), f"File {index + 1} of {len(parts)}")
                pages = f"{part[0] + 1}-{part[-1] + 1}" if len(part) > 1 else f"{part[0] + 1}"
                with copy_pages(pdf, part) as copy:
                    copy.save(out.new(f"{path.stem}{self.suffix}_{pages}.pdf"))
        return Result(out.paths)
