from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Signal

from filetoolkit.core.base import Cancelled, Operation, Result, ToolkitError


class Job(QThread):
    """Runs an operation in the background. Afterwards, either `result` or `error` is set."""

    progressed = Signal(int, str)  # percent, message

    def __init__(
        self, operation: Operation, inputs: list[Path], params: dict[str, Any], output_dir: Path | None
    ):
        super().__init__()
        self.arguments = inputs, params, output_dir
        self.operation = operation
        self.result: Result | None = None
        self.error = ""

    def cancel(self) -> None:
        self.requestInterruption()

    def run(self) -> None:
        try:
            self.result = self.operation.execute(*self.arguments, self._report)
        except Cancelled:
            self.error = "Cancelled. Nothing was saved."
        except (ToolkitError, OSError) as error:
            self.error = str(error)
        except Exception:  # already logged by execute()
            self.error = "Something went wrong. The log file has the details."

    def _report(self, fraction: float, message: str) -> None:
        if self.isInterruptionRequested():
            raise Cancelled
        self.progressed.emit(round(fraction * 100), message)
