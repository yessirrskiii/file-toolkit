from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pdf import open_pdf


class AddPassword(Operation):
    id = "add-password"
    name = "Add password"
    description = "Save a copy that only opens with a password."
    category = "PDF"
    suffix = "_protected"
    requires = ("pikepdf",)
    params = (
        Param(
            "password",
            "password",
            "Needed to open the new file. It can't be recovered if you forget it.",
            required=True,
            confirm=True,
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        from pikepdf import Encryption, Permissions

        path, password = inputs[0], params["password"]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            if pdf.is_encrypted:
                raise ToolkitError(f"{path.name} already has restrictions. Use Remove password first.")
            progress(0, "Saving")
            everything = Permissions(modify_assembly=True)  # the only one that is off by default
            pdf.save(
                out.new(f"{path.stem}{self.suffix}.pdf"),
                encryption=Encryption(owner=password, user=password, allow=everything),
            )
        return Result(out.paths)
