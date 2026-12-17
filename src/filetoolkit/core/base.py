"""What an operation is. The CLI and the GUI are both built from these classes."""

import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from filetoolkit.core import deps


class ToolkitError(Exception):
    """A problem the user can understand and fix. The message is shown as is."""


class Cancelled(Exception):
    """Raised by a progress callback to stop the running operation."""


# Called with the fraction done (0 to 1) and a short message.
Progress = Callable[[float, str], None]


class FileKind(Enum):
    PDF = "PDF"
    IMAGE = "image"
    TEXT = "text"
    VIDEO = "video"
    AUDIO = "audio or video"


@dataclass(frozen=True)
class Param:
    name: str
    kind: Literal["text", "pages", "order", "int", "float", "bool", "choice", "password", "file"]
    help: str
    default: Any = None
    required: bool = False
    choices: tuple[str, ...] = ()
    min: float | None = None
    max: float | None = None
    label: str = ""  # shown in the window; made from the name if empty
    confirm: bool = False  # for passwords: the terminal asks twice, to catch typing mistakes

    def parse(self, value: Any) -> Any:
        """Turn a value from the CLI or the GUI into a checked one."""
        if value is None or value == "":
            if self.required:
                raise ToolkitError(f"'{self.name}' is required.")
            return self.default
        if self.kind in ("int", "float"):
            try:
                value = int(value) if self.kind == "int" else float(value)
            except ValueError:
                raise ToolkitError(f"'{self.name}' must be a number, not '{value}'.") from None
            if self.min is not None and value < self.min:
                raise ToolkitError(f"'{self.name}' must be at least {self.min}.")
            if self.max is not None and value > self.max:
                raise ToolkitError(f"'{self.name}' must be at most {self.max}.")
        if self.kind == "choice" and value not in self.choices:
            raise ToolkitError(f"'{self.name}' must be one of: {', '.join(self.choices)}.")
        return value


@dataclass(frozen=True)
class Result:
    outputs: list[Path]
    message: str = ""


class Operation(ABC):
    id: str
    name: str
    description: str
    category: str
    suffix: str  # added to the name of the output file
    input_kind: FileKind = FileKind.PDF
    output_kind: FileKind = FileKind.PDF
    min_inputs: int = 1
    max_inputs: int | None = 1  # None means no limit
    batch: bool = True  # with max_inputs 1: given several files, run once for each
    params: tuple[Param, ...] = ()
    requires: tuple[str, ...] = ()  # ids from core/deps.py
    placeable: bool = False  # the window can place it on a page by hand: see ui/place.py

    @abstractmethod
    def run(
        self, inputs: list[Path], params: dict[str, Any], output_dir: Path, progress: Progress
    ) -> Result:
        """Do the work. Inputs and params are already checked."""

    def execute(
        self,
        inputs: list[Path],
        params: dict[str, Any] | None = None,
        output_dir: Path | None = None,
        progress: Progress = lambda fraction, message: None,
    ) -> Result:
        """Check everything, then run. The CLI and the GUI call this, not run()."""
        missing = deps.missing(self.requires)
        if missing:
            hints = " ".join(dep.hint for dep in missing)
            raise ToolkitError(f"{self.name} is unavailable. {hints}")

        if len(inputs) < self.min_inputs:
            raise ToolkitError(f"{self.name} needs at least {self.min_inputs} file(s).")
        each = self.max_inputs == 1 and len(inputs) > 1
        if each and not self.batch:
            raise ToolkitError(f"{self.name} takes one file at a time.")
        if self.max_inputs is not None and len(inputs) > self.max_inputs and not each:
            raise ToolkitError(f"{self.name} takes at most {self.max_inputs} file(s).")
        for path in inputs:
            if not path.is_file():
                raise ToolkitError(f"File not found: {path}")

        given = params or {}
        unknown = given.keys() - {param.name for param in self.params}
        if unknown:
            raise ToolkitError(f"Unknown option(s): {', '.join(sorted(unknown))}.")
        checked = {param.name: param.parse(given.get(param.name)) for param in self.params}

        secret = {param.name for param in self.params if param.kind == "password"}
        shown = {name: value for name, value in checked.items() if name not in secret}
        logging.info("%s %s %s", self.id, [str(path) for path in inputs], shown)
        try:
            if each:
                result = self._run_each(inputs, checked, output_dir, progress)
            else:
                folder = output_dir or inputs[0].parent
                folder.mkdir(parents=True, exist_ok=True)
                result = self.run(inputs, checked, folder, progress)
        except (ToolkitError, Cancelled) as error:
            logging.info("%s stopped: %r", self.id, error)
            raise
        except Exception:
            logging.exception("%s failed", self.id)
            raise
        logging.info("%s created %s", self.id, [str(path) for path in result.outputs])
        return result

    def _run_each(
        self, inputs: list[Path], params: dict[str, Any], output_dir: Path | None, progress: Progress
    ) -> Result:
        """Run once per file. A file that can't be used is skipped, but cancelling keeps nothing."""
        from filetoolkit.core.batch import shorten

        outputs: list[Path] = []
        notes: list[str] = []
        failed = 0
        try:
            for index, path in enumerate(inputs):

                def report(fraction: float, message: str, index=index, path=path) -> None:
                    text = f"{path.name}: {message}" if message else path.name
                    progress((index + fraction) / len(inputs), text)

                report(0, "")
                folder = output_dir or path.parent  # each result next to its own file
                folder.mkdir(parents=True, exist_ok=True)
                try:
                    result = self.run([path], params, folder, report)
                except ToolkitError as error:
                    logging.info("%s skipped %s: %s", self.id, path, error)
                    notes.append(str(error))
                    failed += 1
                    continue
                outputs += result.outputs
                if result.message:
                    notes.append(f"{path.name}: {result.message}")
        except BaseException:
            for output in outputs:
                output.unlink(missing_ok=True)
            raise
        if failed == len(inputs):
            raise ToolkitError(shorten(notes))
        if failed:
            notes.insert(0, f"{failed} of {len(inputs)} files were skipped:")
        return Result(outputs, shorten(notes))
