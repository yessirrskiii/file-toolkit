"""The app's own files: settings.json and filetoolkit.log."""

import json
import logging
import os
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from filetoolkit.core.base import Operation, ToolkitError

# Options without a saved default: secrets, and page orders that belong to one file
UNSAVED = ("password", "order")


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
    _check_suffix(suffix)
    unknown = values.keys() - {param.name for param in operation.params if param.kind not in UNSAVED}
    if unknown:
        raise ToolkitError(f"{operation.id} has no option '{min(unknown)}'.")
    operation.suffix = suffix
    operation.params = tuple(
        param
        if values.get(param.name) is None
        else replace(param, default=param.parse(values[param.name]))
        for param in operation.params
    )


def _check_suffix(suffix: str) -> None:
    if any(character in '<>:"/\\|?*' for character in suffix):
        raise ToolkitError(f"the ending '{suffix}' can't be part of a file name.")


def save_settings(output_dir: str, values: dict[str, dict], built_in: dict[str, Operation]) -> None:
    """Save the settings screen. Only what differs from the built-in defaults is kept.

    values has, for each operation id, its "suffix" and its options as the screen shows them.
    Other parts of settings.json stay as they are.
    """
    operations = {}
    for id, given in values.items():
        operation = built_in[id]
        given = dict(given)
        suffix = given.pop("suffix", operation.suffix)
        changed = {}
        try:
            _check_suffix(suffix)
            if suffix != operation.suffix:
                changed["suffix"] = suffix
            for param in operation.params:
                if param.kind in UNSAVED or given.get(param.name) in (None, ""):
                    continue  # empty: keep the built-in default, even for a required option
                value = param.parse(given[param.name])
                if value != param.default:
                    changed[param.name] = value
        except ToolkitError as error:
            raise ToolkitError(f"{operation.name}: {error}") from None
        if changed:
            operations[id] = changed
    settings = read_settings()
    settings["output_dir"] = output_dir.strip().strip('"')
    settings["operations"] = operations
    write_settings(settings)


def write_settings(settings: dict) -> None:
    settings_file().write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")


def read_settings(strict: bool = False) -> dict:
    """The settings as saved, or nothing if the file is missing.

    A broken file also gives nothing, unless strict is set: then it raises, so that saving
    one part doesn't throw away the rest.
    """
    if strict and not settings_file().exists():
        return {}
    try:
        settings = json.loads(settings_file().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        if strict:
            raise ToolkitError(f"There is a mistake in {settings_file()}: {error}") from None
        return {}
    if not isinstance(settings, dict):
        if strict:
            raise ToolkitError(f"There is a mistake in {settings_file()}: it isn't a list of settings.")
        return {}
    return settings
