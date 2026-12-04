from filetoolkit.core.base import FileKind, Operation, Param
from filetoolkit.core.batch import convert_each
from filetoolkit.core.images import convert_image


class ConvertImage(Operation):
    id = "convert-image"
    name = "Convert images"
    description = "Save images in another format. Takes many at once, including iPhone photos."
    category = "Image"
    suffix = ""
    input_kind = FileKind.IMAGE
    output_kind = FileKind.IMAGE
    max_inputs = None
    requires = ("pillow", "pillow-heif")
    params = (
        Param(
            "format",
            "choice",
            "jpg: works everywhere. png: no quality loss. webp, avif: smaller files.",
            default="jpg",
            choices=("jpg", "png", "webp", "avif", "tiff", "bmp"),
        ),
        Param(
            "quality",
            "int",
            "From 1 to 100. Only used for jpg, webp and avif.",
            default=90,
            min=1,
            max=100,
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        return convert_each(
            inputs,
            output_dir,
            progress,
            lambda path: f"{path.stem}{self.suffix}.{params['format']}",
            lambda path, target, report: convert_image(path, target, params["quality"]),
        )
