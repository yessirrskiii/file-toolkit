"""Opens and saves pictures, including HEIC photos from iPhones."""

from pathlib import Path

from filetoolkit.core.base import ToolkitError

# What each format can store as it is. Other pictures are converted to RGB or RGBA first.
MODES = {
    ".png": {"1", "L", "LA", "P", "RGB", "RGBA", "I;16"},
    ".tif": {"1", "L", "RGB", "RGBA", "I;16"},
    ".webp": {"RGB", "RGBA"},
    ".avif": {"RGB", "RGBA"},
    ".jpg": {"L", "RGB"},
    ".bmp": {"L", "RGB"},
}
SAME_FORMAT = {".jpeg": ".jpg", ".tiff": ".tif"}
COLOUR_MODES = {"P", "RGB", "RGBA"}


def open_image(source):
    from PIL import Image
    from pillow_heif import register_heif_opener

    register_heif_opener()
    return Image.open(source)


def flatten(image):
    """Put a transparent picture on a white background."""
    from PIL import Image

    image = image.convert("RGBA")
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    return flat


def convert_image(
    path: Path, target: Path, quality: int, max_side: int | None = None, allow_several: bool = True
) -> str:
    """Save a picture in the format of the target's extension. Returns a note for the user, or ""."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with open_image(path) as source:
            # Photos from phones can hold extra pictures too, but those aren't pages or an animation.
            several = getattr(source, "n_frames", 1) > 1 and source.format not in ("MPO", "HEIF")
            if several and not allow_several:
                raise ToolkitError(f"{path.name} is animated or has several pages, so it was skipped.")
            image = ImageOps.exif_transpose(source)
        info, old_mode = image.info, image.mode

        if max_side and max(image.size) > max_side:
            if image.mode in ("1", "P"):  # these can't be resized smoothly
                image = image.convert("RGBA" if image.has_transparency_data else "RGB")
            image.thumbnail((max_side, max_side))
        image = _fit(image, MODES[SAME_FORMAT.get(target.suffix.lower(), target.suffix.lower())])

        options = {name: info[name] for name in ("exif", "dpi") if info.get(name)}
        # A colour profile only fits the kind of colours it was made for.
        if image.mode == old_mode or {image.mode, old_mode} <= COLOUR_MODES:
            options["icc_profile"] = info.get("icc_profile")
        if target.suffix.lower() in (".tif", ".tiff"):
            options["compression"] = "tiff_lzw"
            if "exif" in options:  # compressed TIFFs can't hold the location or camera settings
                exif = Image.Exif()
                exif.load(options["exif"])
                options["exif"] = exif
                for group in (0x8769, 0x8825):
                    exif.pop(group, None)
        else:
            options |= {"quality": quality, "optimize": True}
        image.save(target, **options)
    except ToolkitError:
        raise
    except UnidentifiedImageError as error:
        raise ToolkitError(f"{path.name} can't be used: it's damaged or not an image.") from error
    except Exception as error:  # Pillow has many kinds of errors for bad images
        raise ToolkitError(f"{path.name} can't be used: {error}") from error
    return f"{path.name}: only the first picture was converted." if several else ""


def _fit(image, modes: set[str]):
    if image.mode == "I;16" and "I;16" not in modes:  # Pillow would turn most of it white
        image = image.point(lambda value: value / 256).convert("L")
    transparent = image.has_transparency_data
    if transparent and "RGBA" not in modes:
        return flatten(image)
    if image.mode in modes and not (transparent and image.mode in ("L", "RGB") and "P" not in modes):
        return image
    return image.convert("RGBA" if transparent else "RGB")
