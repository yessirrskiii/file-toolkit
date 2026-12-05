from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf


class Reorder(Operation):
    id = "reorder"
    name = "Reorder"
    description = "Change the order of the pages."
    category = "PDF"
    suffix = "_reordered"
    batch = False  # the new order belongs to one file
    requires = ("pikepdf",)
    params = (
        Param(
            "order",
            "order",
            "New order, such as 3,1,2. Pages you leave out follow in their old order.",
            required=True,
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Moving pages")
            count = len(pdf.pages)
            order = parse_pages(params["order"], count)
            if len(set(order)) < len(order):
                raise ToolkitError("The new order has the same page more than once.")
            order += sorted(set(range(count)) - set(order))
            if order == list(range(count)):
                raise ToolkitError("The pages are already in this order.")

            pages = list(pdf.pages)
            del pdf.pages[:]
            for index in order:
                pdf.pages.append(pages[index])
            if "/PageLabels" in pdf.Root:  # the old page numbers no longer match
                del pdf.Root.PageLabels
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths)
