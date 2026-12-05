from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pdf import open_pdf

# PDFs can store each detail in two places: the old list and the newer XMP data.
FIELDS = {
    "title": ("/Title", "dc:title"),
    "author": ("/Author", "dc:creator"),
    "subject": ("/Subject", "dc:description"),
    "keywords": ("/Keywords", "pdf:Keywords"),
}


class EditMetadata(Operation):
    id = "edit-metadata"
    name = "Edit metadata"
    description = "Change the title, author, subject and keywords. Empty ones stay as they are."
    category = "PDF"
    suffix = "_edited"
    requires = ("pikepdf",)
    params = (
        Param("title", "text", "New title."),
        Param("author", "text", "New author."),
        Param("subject", "text", "New subject."),
        Param("keywords", "text", "New keywords, such as invoice, 2026."),
        Param(
            "clear",
            "bool",
            "First remove all the old details, including the dates and the program used.",
            default=False,
            label="Remove old",
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        changes = {name: params[name] for name in FIELDS if params[name]}
        if not changes and not params["clear"]:
            raise ToolkitError("Give at least one new detail, or choose to remove the old ones.")

        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Saving")
            if params["clear"]:
                del pdf.docinfo
                if "/Metadata" in pdf.Root:
                    del pdf.Root.Metadata
            for name, value in changes.items():
                pdf.docinfo[FIELDS[name][0]] = value
            if changes and "/Metadata" in pdf.Root:
                # Updating the old list from here would delete details that are only in the old list.
                with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as xmp:
                    for name, value in changes.items():
                        xmp[FIELDS[name][1]] = [value] if name == "author" else value
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths)
