"""The app's own files: settings.json and filetoolkit.log."""

import json
import logging
import os
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from filetoolkit.core.base import Operation, ToolkitError


def app_folder() -> Path:
    folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "filetoolkit"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def settings_file() -> Path:
    return app_folder() / "settings.json"


def log_file() -> Path:
    return app_folder() / "filetoolkit.log"


def start_logging() -> None:
    with suppress(OSError):  # missing, or in use by another window
        if log_file().stat().st_size > 1_000_000:
            log_file().unlink()
    logging.basicConfig(
        filename=log_file(),
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def apply_settings(operations: dict[str, Operation]) -> Path | None:
    """Use the defaults from settings.json. Returns the default output folder, if one is set."""
    if not settings_file().exists():
        return None
    try:
        settings = json.loads(settings_file().read_text(encoding="utf-8-sig"))
        for id, values in settings.get("operations", {}).items():
            if id in operations:
                _apply(operations[id], dict(values))
        output_dir = settings.get("output_dir")
        return Path(output_dir) if output_dir else None
    except (ValueError, TypeError, AttributeError, ToolkitError) as error:
        raise ToolkitError(f"There is a mistake in {settings_file()}: {error}") from error


def _apply(operation: Operation, values: dict) -> None:
    suffix = values.pop("suffix", operation.suffix)
    if any(character in '<>:"/\\|?*' for character in suffix):
        raise ToolkitError(f"the suffix '{suffix}' can't be part of a file name.")
    unknown = values.keys() - {param.name for param in operation.params if param.kind != "password"}
    if unknown:
        raise ToolkitError(f"{operation.id} has no option '{min(unknown)}'.")
    operation.suffix = suffix
    operation.params = tuple(
        param
        if values.get(param.name) is None
        else replace(param, default=param.parse(values[param.name]))
        for param in operation.params
    )


def create_settings_file(operations: dict[str, Operation]) -> None:
    """Write the current defaults to settings.json, as a starting point for editing."""
    settings = {
        "output_dir": "",
        "operations": {
            operation.id: {"suffix": operation.suffix}
            | {param.name: param.default for param in operation.params if param.kind != "password"}
            for operation in operations.values()
        },
    }
    settings_file().write_text(json.dumps(settings, indent=2), encoding="utf-8")
