from filetoolkit.core.base import FileKind, Operation, Param
from filetoolkit.core.batch import convert_each
from filetoolkit.core.images import MODES, SAME_FORMAT, convert_image


class CompressImage(Operation):
    id = "compress-image"
    name = "Compress images"
    description = "Make images smaller, in the same format. iPhone photos become JPG."
    category = "Image"
    suffix = "_compressed"
    input_kind = FileKind.IMAGE
    output_kind = FileKind.IMAGE
    max_inputs = None
    requires = ("pillow", "pillow-heif")
    params = (
        Param(
            "quality",
            "int",
            "From 1 to 100. Lower is smaller. Only used for jpg, webp and avif.",
            default=75,
            min=1,
            max=100,
        ),
        Param(
            "max_side",
            "int",
            "Longest side in pixels, such as 1920. Without it, the size stays the same.",
            min=1,
            label="Longest side",
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        def new_name(path):
            known = path.suffix.lower() in (*MODES, *SAME_FORMAT)
            return f"{path.stem}{self.suffix}{path.suffix if known else '.jpg'}"

        def convert(path, target, report):
            return convert_image(
                path, target, params["quality"], params["max_side"], allow_several=False
            )

        return convert_each(inputs, output_dir, progress, new_name, convert, only_smaller=True)
