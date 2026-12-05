"""Makes one new file from each input. A file that can't be used doesn't stop the others."""

import logging
from collections.abc import Callable
from pathlib import Path

from filetoolkit.core.base import Progress, Result, ToolkitError
from filetoolkit.core.output import OutputFiles, size_change

MAX_NOTES = 5


def convert_each(
    inputs: list[Path],
    output_dir: Path,
    progress: Progress,
    new_name: Callable[[Path], str],
    convert: Callable[[Path, Path, Callable[[float], None]], str],
    only_smaller: bool = False,
) -> Result:
    """Call convert(input, target, report) for each file. It returns a note for the user, or "".

    report(fraction) shows how much of that file is done. With only_smaller, files that
    don't shrink aren't saved.
    """
    notes, failed, before, after = [], False, 0, 0
    with OutputFiles(output_dir) as out:
        for index, path in enumerate(inputs):

            def report(fraction: float, index=index, path=path) -> None:
                progress((index + fraction) / len(inputs), path.name)

            report(0)
            target = out.new(new_name(path))
            try:
                note = convert(path, target, report)
            except ToolkitError as error:
                out.discard(target)
                notes.append(str(error))
                failed = True
                continue
            old_size, new_size = path.stat().st_size, target.stat().st_size
            if only_smaller and new_size >= old_size:
                out.discard(target)
                notes.append(f"Not saved: {path.name} doesn't get smaller this way.")
                continue
            before, after = before + old_size, after + new_size
            if note:
                notes.append(note)
        if failed and not after:
            raise ToolkitError(shorten(notes))
    if only_smaller and after:
        notes.insert(0, size_change(before, after))
    return Result(out.paths, shorten(notes))


def shorten(notes: list[str]) -> str:
    """Join notes for the user, but only the first few. The log gets them all."""
    for note in notes:
        logging.info(note)
    if len(notes) > MAX_NOTES:
        notes = [*notes[:MAX_NOTES], f"And {len(notes) - MAX_NOTES} more. The log file has them all."]
    return "\n".join(notes)
