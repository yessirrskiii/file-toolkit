import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO

from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages
from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.pdfium import open_document, picture, text
from filetoolkit.core.stamp import cover
from filetoolkit.core.tesseract import check_languages, text_layer

DPI = 300
MAX_PIXELS = 10_000  # longest side of a page's picture


class Ocr(Operation):
    id = "ocr"
    name = "OCR"
    description = "Make scanned pages searchable, so that you can also copy their text."
    category = "PDF"
    suffix = "_ocr"
    requires = ("pikepdf", "pypdfium2", "pillow", "tesseract")
    params = (
        Param("language", "text", "ita: Italian. eng: English. ita+eng: both.", default="ita+eng"),
        Param("pages", "pages", "Pages to read, such as 1-3,5,8-end.", default="1-end"),
        Param(
            "force",
            "bool",
            "Also read pages that already have text. They may end up with it twice.",
            default=False,
            label="Read all",
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        import pikepdf

        path, languages = inputs[0], params["language"]
        check_languages(languages)
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            indexes = sorted(set(parse_pages(params["pages"], len(pdf.pages))))
            if not params["force"]:
                progress(0, "Looking for scanned pages")
                with open_document(path) as document:
                    indexes = [index for index in indexes if not text(document, index).strip()]
                if not indexes:
                    raise ToolkitError(f"{path.name} already has text on these pages.")

            def read(index: int) -> bytes:
                with open_document(path) as document:
                    scale = min(DPI / 72, MAX_PIXELS / max(document.get_page_size(index)))
                    image = picture(document, index, scale)
                return text_layer(image, scale * 72, languages)

            progress(0, f"Reading {len(indexes)} page(s)")
            pool = ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1))
            try:
                jobs = {pool.submit(read, index): index for index in indexes}
                for done, job in enumerate(as_completed(jobs), 1):
                    with pikepdf.open(BytesIO(job.result())) as layer:
                        cover(pdf, pdf.pages[jobs[job]], layer.pages[0])
                    progress(done / len(indexes), f"{done} of {len(indexes)} page(s) read")
            finally:
                pool.shutdown(cancel_futures=True)
            pdf.save(out.new(f"{path.stem}{self.suffix}.pdf"), encryption=pdf.is_encrypted)
        return Result(out.paths, f"{len(indexes)} page(s) read.")
