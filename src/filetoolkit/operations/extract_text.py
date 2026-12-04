from filetoolkit.core.base import FileKind, Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.pdfium import open_document, text


class ExtractText(Operation):
    id = "extract-text"
    name = "Extract text"
    description = "Save the text of a PDF as a .txt file."
    category = "PDF"
    suffix = ""
    output_kind = FileKind.TEXT
    requires = ("pikepdf", "pypdfium2")
    params = (Param("pages", "pages", "Pages to read, such as 1-3,5,8-end.", default="1-end"),)

    def run(self, inputs, params, output_dir, progress):
        path = inputs[0]
        with open_pdf(path) as pdf:
            pages = parse_pages(params["pages"], len(pdf.pages))
        texts = []
        with open_document(path) as pdf:
            for done, index in enumerate(pages):
                progress(done / len(pages), f"Page {index + 1}")
                texts.append(text(pdf, index).strip())
        if not any(texts):
            raise ToolkitError(f"{path.name} has no text. It may be a scan, which needs OCR first.")
        with OutputFiles(output_dir) as out:
            content = "\n\n".join(filter(None, texts)) + "\n"
            out.new(f"{path.stem}{self.suffix}.txt").write_text(content, encoding="utf-8")
        return Result(out.paths)
