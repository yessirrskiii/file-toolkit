from contextlib import ExitStack
from io import BytesIO

from pdftoolkit.core.base import FileKind, Operation, Param, Result, ToolkitError
from pdftoolkit.core.output import OutputFiles

PAGE_SIZES = {"a4": (210, 297), "letter": (215.9, 279.4)}  # millimetres


class ImagesToPdf(Operation):
    id = "images-to-pdf"
    name = "Images to PDF"
    description = "Put images into one PDF, one per page, without losing quality."
    category = "Convert"
    suffix = ""
    input_kind = FileKind.IMAGE
    max_inputs = None
    requires = ("pikepdf", "pillow", "img2pdf")
    params = (
        Param(
            "size",
            "choice",
            "Page size. image: each page is as big as its image.",
            default="a4",
            choices=(*PAGE_SIZES, "image"),
        ),
        Param(
            "orientation",
            "choice",
            "auto: follows each image. Not used when the size is image.",
            default="auto",
            choices=("auto", "portrait", "landscape"),
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        import img2pdf
        import pikepdf

        layout = None
        if params["size"] != "image":
            size = [img2pdf.mm_to_pt(side) for side in PAGE_SIZES[params["size"]]]
            if params["orientation"] == "landscape":
                size.reverse()
            layout = img2pdf.get_layout_fun(size, auto_orient=params["orientation"] == "auto")

        with OutputFiles(output_dir) as out, ExitStack() as open_files:
            result = open_files.enter_context(pikepdf.new())
            for index, path in enumerate(inputs):
                progress(index / len(inputs), f"Adding {path.name}")
                page = BytesIO(image_to_pdf(path, layout))
                source = open_files.enter_context(pikepdf.open(page))
                result.pages.extend(source.pages)
            progress(1, "Saving")
            result.save(out.new(f"{inputs[0].stem}{self.suffix}.pdf"))
        return Result(out.paths)


def image_to_pdf(path, layout) -> bytes:
    import img2pdf
    from PIL import Image, ImageOps

    options = {"rotation": img2pdf.Rotation.ifvalid}
    if layout:
        options["layout_fun"] = layout
    try:
        data = path.read_bytes()
        with Image.open(BytesIO(data)) as image:
            if image.has_transparency_data:  # PDF pages are white underneath
                image = ImageOps.exif_transpose(image).convert("RGBA")
                flat = Image.new("RGB", image.size, "white")
                flat.paste(image, mask=image.getchannel("A"))
                buffer = BytesIO()
                flat.save(buffer, "PNG", dpi=image.info.get("dpi", (96, 96)))
                data = buffer.getvalue()
        return img2pdf.convert(data, **options)
    except Exception as error:  # img2pdf and Pillow have many kinds of errors for bad images
        raise ToolkitError(f"{path.name} can't be used: {error}") from error
