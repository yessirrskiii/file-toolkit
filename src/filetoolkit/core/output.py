"""Safe output files: nothing is overwritten, and failed jobs leave nothing behind."""

import shutil
import tempfile
from pathlib import Path


class OutputFiles:
    """Collects an operation's files and moves them into place only if it succeeds.

    with OutputFiles(output_dir) as out:
        pdf.save(out.new("report_merged.pdf"))
    return Result(out.paths)
    """

    def __init__(self, folder: Path):
        self.folder = folder
        self.paths: list[Path] = []  # final locations, filled in on success

    def __enter__(self) -> "OutputFiles":
        self._staging = Path(tempfile.mkdtemp(prefix="~filetoolkit-", dir=self.folder))
        self._staged: list[Path] = []
        return self

    def new(self, name: str) -> Path:
        """Return a temporary path to write to. `name` is the wanted final name."""
        # Each file gets its own folder, so two files can want the same name.
        path = Path(tempfile.mkdtemp(dir=self._staging)) / name
        self._staged.append(path)
        return path

    def discard(self, path: Path) -> None:
        """Don't keep a file that new() returned."""
        self._staged.remove(path)

    def __exit__(self, error_type, error, traceback) -> None:
        try:
            if error_type is None:
                self._publish()
        finally:
            shutil.rmtree(self._staging, ignore_errors=True)

    def _publish(self) -> None:
        try:
            for path in self._staged:
                self.paths.append(_move_without_overwriting(path, self.folder))
        except BaseException:
            for path in self.paths:
                path.unlink(missing_ok=True)
            raise


def size_change(before: int, after: int) -> str:
    return f"{readable_size(before)} to {readable_size(after)} ({1 - after / before:.0%} smaller)"


def readable_size(size: int) -> str:
    return f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{size / 1e3:.0f} KB"


def _move_without_overwriting(source: Path, folder: Path) -> Path:
    number = 1
    while True:
        suffix = "" if number == 1 else f" ({number})"
        target = folder / f"{source.stem}{suffix}{source.suffix}"
        if not target.exists():
            try:
                return source.rename(target)
            except FileExistsError:  # Windows: something else just took the name
                pass
        number += 1
