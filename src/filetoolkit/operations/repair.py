from filetoolkit.core.base import Operation, Result
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pdf import open_pdf


class Repair(Operation):
    id = "repair"
    name = "Repair"
    description = "Rebuild a damaged PDF. The copy also opens faster on websites."
    category = "PDF"
    suffix = "_repaired"
    requires = ("pikepdf",)

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Rebuilding")
            pages = len(pdf.pages)
            pdf.save(
                out.new(f"{path.stem}{self.suffix}.pdf"), linearize=True, encryption=pdf.is_encrypted
            )
            damaged = bool(pdf.get_warnings())
        if damaged:
            return Result(out.paths, f"Damage was found. Check the new file: it has {pages} page(s).")
        return Result(out.paths, "No damage was found.")
