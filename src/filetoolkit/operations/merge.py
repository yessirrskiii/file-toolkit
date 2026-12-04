from contextlib import ExitStack

from filetoolkit.core.base import Operation, Result
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pdf import add_pages, open_pdf


class Merge(Operation):
    id = "merge"
    name = "Merge"
    description = "Join several PDFs into one, in the order given."
    category = "PDF"
    suffix = "_merged"
    min_inputs = 2
    max_inputs = None
    requires = ("pikepdf",)

    def run(self, inputs, params, output_dir, progress):
        import pikepdf

        with OutputFiles(output_dir) as out, ExitStack() as open_files:
            merged = open_files.enter_context(pikepdf.new())
            for index, path in enumerate(inputs):
                progress(index / len(inputs), f"Adding {path.name}")
                # Sources stay open until the save, which still reads from them.
                source = open_files.enter_context(open_pdf(path))
                add_pages(merged, source)
            progress(1, "Saving")
            merged.save(out.new(f"{inputs[0].stem}{self.suffix}.pdf"))
        return Result(out.paths)
