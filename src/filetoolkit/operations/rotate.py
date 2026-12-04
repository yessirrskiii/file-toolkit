from filetoolkit.core.base import Operation, Param, Result
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf


class Rotate(Operation):
    id = "rotate"
    name = "Rotate"
    description = "Rotate all pages or selected ones."
    category = "PDF"
    suffix = "_rotated"
    requires = ("pikepdf",)
    params = (
        Param("angle", "choice", "Degrees clockwise.", default="90", choices=("90", "180", "270")),
        Param("pages", "pages", "Pages to rotate, such as 1-3,5,8-end.", default="1-end"),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Rotating pages")
            for index in set(parse_pages(params["pages"], len(pdf.pages))):
                pdf.pages[index].rotate(int(params["angle"]), relative=True)
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths)
