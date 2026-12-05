from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pdf import open_pdf


class RemovePassword(Operation):
    id = "remove-password"
    name = "Remove password"
    description = "Save a copy that opens without its password. You need to know the password."
    category = "PDF"
    suffix = "_unlocked"
    requires = ("pikepdf",)
    params = (Param("password", "password", "The current password.", required=True),)

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path, params["password"]) as pdf:
            if not pdf.is_encrypted:
                raise ToolkitError(f"{path.name} has no password.")
            progress(0, "Saving")
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=False)
        return Result(out.paths)
