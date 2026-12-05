import logging
from io import BytesIO

from filetoolkit.core.base import FileKind, Operation, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pdf import open_pdf


class ExtractImages(Operation):
    id = "extract-images"
    name = "Extract images"
    description = "Save the images inside a PDF in their original quality."
    category = "PDF"
    suffix = "_image"
    output_kind = FileKind.IMAGE
    requires = ("pikepdf", "pillow")

    def run(self, inputs, params, output_dir, progress):
        from pikepdf import PdfImage

        path = inputs[0]
        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            images = find_images(pdf)
            if not images:
                raise ToolkitError(f"{path.name} has no images.")
            saved = 0
            for index, image in enumerate(images):
                progress(index / len(images), f"Image {index + 1} of {len(images)}")
                data = BytesIO()
                try:
                    extension = PdfImage(image).extract_to(stream=data)
                except Exception as error:  # damaged, or a format pikepdf can't read
                    logging.info("%s: image %s skipped: %r", path.name, index + 1, error)
                    continue
                saved += 1
                out.new(f"{path.stem}{self.suffix}_{saved}{extension}").write_bytes(data.getvalue())
            skipped = len(images) - saved
            if not saved:
                raise ToolkitError(f"The images in {path.name} can't be extracted. Try PDF to images.")
        return Result(out.paths, f"{skipped} couldn't be extracted. Try PDF to images." if skipped else "")


def find_images(pdf) -> list:
    """Return each image once, in page order."""
    found = {}
    for page in pdf.pages:
        for image in page.get_images(recursive=True).values():
            found.setdefault(image.objgen, image)
    return list(found.values())
