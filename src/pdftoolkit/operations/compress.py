from io import BytesIO
from math import hypot

from pdftoolkit.core.base import Operation, Param, Result, ToolkitError
from pdftoolkit.core.output import OutputFiles
from pdftoolkit.core.pdf import open_pdf

# Image resolution (DPI) and JPEG quality
PRESETS = {
    "screen": (72, 50),
    "ebook": (150, 70),
    "printer": (300, 80),
    "prepress": (300, 90),
}


class Compress(Operation):
    id = "compress"
    name = "Compress"
    description = "Make a PDF smaller by reducing its images."
    category = "Optimize"
    suffix = "_compressed"
    requires = ("pikepdf", "pillow")
    params = (
        Param(
            "preset",
            "choice",
            "screen: smallest file. ebook: everyday use. printer: printing. prepress: best images.",
            default="ebook",
            choices=tuple(PRESETS),
            label="Quality",
        ),
        Param(
            "dpi",
            "int",
            "Image resolution from 20 to 1200. Without it, the preset decides.",
            min=20,
            max=1200,
            label="DPI",
        ),
    )

    def run(self, inputs, params, output_dir, progress):
        import pikepdf

        path = inputs[0]
        preset_dpi, quality = PRESETS[params["preset"]]
        dpi = params["dpi"] or preset_dpi

        with OutputFiles(output_dir) as out, open_pdf(path) as pdf:
            progress(0, "Looking for images")
            try:
                images = find_images(pdf)
            except pikepdf.PdfError as error:
                raise ToolkitError(f"{path.name} has a damaged page.") from error
            for index, (image, width, height) in enumerate(images):
                progress(index / len(images), f"Image {index + 1} of {len(images)}")
                shrink(image, width / 72 * dpi, height / 72 * dpi, quality)

            progress(1, "Saving")
            target = out.new(f"{path.stem}{self.suffix}.pdf")
            pdf.save(
                target,
                object_stream_mode=pikepdf.ObjectStreamMode.generate,
                recompress_flate=True,
                encryption=pdf.is_encrypted,  # keep existing restrictions
            )
            before, after = path.stat().st_size, target.stat().st_size
            if after >= before:
                out.discard(target)
                return Result([], f"No file saved: {path.name} doesn't get smaller this way.")
        saved = f"{1 - after / before:.0%} smaller"
        return Result(out.paths, f"{readable_size(before)} to {readable_size(after)} ({saved})")


def find_images(pdf) -> list[tuple]:
    """Return each image with the largest width and height (in points) it is shown at."""
    from pikepdf import Matrix, parse_content_stream

    found = {}

    def scan(content, resources, matrix, parents):
        saved = []
        for instruction in parse_content_stream(content, "q Q cm Do"):
            operator = str(instruction.operator)
            if operator == "q":
                saved.append(matrix)
            elif operator == "Q" and saved:
                matrix = saved.pop()
            elif operator == "cm":
                matrix = to_matrix(instruction.operands) @ matrix
            elif operator == "Do":
                item = resources.get("/XObject", {}).get(str(instruction.operands[0]))
                if item is None:
                    continue
                if item.get("/Subtype") == "/Image":
                    a, b, c, d, _, _ = matrix.shorthand
                    _, width, height = found.get(item.objgen, (item, 0, 0))
                    found[item.objgen] = (item, max(width, hypot(a, b)), max(height, hypot(c, d)))
                elif item.get("/Subtype") == "/Form" and item.objgen not in parents:
                    inner = to_matrix(item.get("/Matrix", (1, 0, 0, 1, 0, 0))) @ matrix
                    inner_resources = item.get("/Resources", resources)
                    scan(item, inner_resources, inner, parents | {item.objgen})

    def to_matrix(numbers):
        return Matrix(*(float(number) for number in numbers))

    for page in pdf.pages:
        unit = float(page.obj.get("/UserUnit", 1))
        scan(page, page.resources, Matrix(unit, 0, 0, unit, 0, 0), frozenset())
    return list(found.values())


def shrink(image, max_width: float, max_height: float, quality: int) -> None:
    """Replace an image with a smaller JPEG, unless that gains little or could damage it."""
    from pikepdf import Name, PdfImage

    mode = jpeg_mode(image)
    if mode is None:
        return
    try:
        picture = PdfImage(image).as_pil_image()
    except Exception:  # an image we can't read simply stays as it is
        return
    if picture.mode != mode:
        return

    scale = max(max_width / picture.width, max_height / picture.height)
    if scale < 0.9:
        size = (max(1, round(picture.width * scale)), max(1, round(picture.height * scale)))
        picture = picture.resize(size)
    data = BytesIO()
    picture.save(data, "JPEG", quality=quality, optimize=True, icc_profile=None)
    if data.tell() > 0.9 * len(image.read_raw_bytes()):
        return

    image.write(data.getvalue(), filter=Name.DCTDecode)
    image.Width, image.Height = picture.size


def jpeg_mode(image) -> str | None:
    """Return "L" (grey) or "RGB" if the image can safely become a JPEG, otherwise None."""
    from pikepdf import Array

    if image.get("/BitsPerComponent") != 8 or "JPXDecode" in str(image.get("/Filter")):
        return None
    if isinstance(image.get("/Mask"), Array):  # transparency based on exact colours
        return None
    if "/Matte" in image.get("/SMask", {}):  # needs a mask of exactly the same size
        return None

    space = image.get("/ColorSpace")
    if isinstance(space, Array) and len(space) == 2 and space[0] == "/ICCBased":
        channels = space[1].get("/N")
    else:
        channels = {"/DeviceGray": 1, "/DeviceRGB": 3}.get(str(space))
    if channels not in (1, 3):
        return None
    if "/Decode" in image and [float(n) for n in image.Decode] != [0, 1] * channels:
        return None
    return "L" if channels == 1 else "RGB"


def readable_size(size: int) -> str:
    return f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{size / 1e3:.0f} KB"
