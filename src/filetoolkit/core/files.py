"""Which file names each kind of input has, and choosing files by folder."""

from pathlib import Path

from filetoolkit.core.base import FileKind, ToolkitError

VIDEO = (
    *(".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv", ".flv"),
    *(".mpg", ".mpeg", ".ts", ".mts", ".m2ts", ".3gp"),
)
AUDIO = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".flac", ".wma", ".aiff", ".aif")
EXTENSIONS = {
    FileKind.PDF: (".pdf",),
    FileKind.IMAGE: (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".avif", ".heic", ".heif"),
    FileKind.TEXT: (".txt",),
    FileKind.VIDEO: VIDEO,
    FileKind.AUDIO: (*AUDIO, *VIDEO),
}


def fits(path: Path, kind: FileKind) -> bool:
    return path.suffix.lower() in EXTENSIONS[kind]


def expand(paths: list[Path], kind: FileKind) -> list[Path]:
    """Replace each folder with its files of this kind, by name. Subfolders are left out."""
    found = []
    for path in paths:
        if not path.is_dir():
            found.append(path)
            continue
        inside = [item for item in path.iterdir() if item.is_file() and fits(item, kind)]
        if not inside:
            raise ToolkitError(f"The folder {path} has no {kind.value} files.")
        found += sorted(inside, key=lambda item: item.name.lower())
    return found
