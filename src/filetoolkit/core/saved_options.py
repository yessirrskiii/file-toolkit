"""Saved options: named sets of a tool's options, kept in settings.json under "saved_options".

{"compress": {"For email": {"preset": "screen", "dpi": 100}}}
"""

from typing import Any

from filetoolkit.core.app_files import UNSAVED, read_settings, write_settings
from filetoolkit.core.base import Operation, ToolkitError


def savable(operation: Operation) -> bool:
    """Whether the tool has options that can be saved."""
    return any(param.kind not in UNSAVED for param in operation.params)


def saved_names(operation_id: str) -> list[str]:
    return sorted(_all().get(operation_id, {}), key=str.casefold)


def saved_values(operation: Operation, name: str) -> dict[str, Any]:
    """The checked values of a set of saved options. Options it doesn't have are left out."""
    values = _all().get(operation.id, {}).get(name)
    if not isinstance(values, dict):
        known = ", ".join(saved_names(operation.id)) or "none yet"
        raise ToolkitError(f"{operation.name} has no saved options called '{name}' (saved: {known}).")
    params = {param.name: param for param in operation.params if param.kind not in UNSAVED}
    try:
        unknown = values.keys() - params.keys()
        if unknown:
            raise ToolkitError(f"there is no option '{min(unknown)}'.")
        return {key: params[key].parse(value) for key, value in values.items()}
    except ToolkitError as error:
        raise ToolkitError(f"The saved options '{name}' of {operation.name} have a mistake: {error}") from None


def save_options(operation: Operation, name: str, values: dict[str, Any]) -> str:
    """Save the options as the window shows them. Returns the name used."""
    name = name.strip()
    if not name:
        raise ToolkitError("Give the saved options a name.")
    kept = {}
    for param in operation.params:
        if param.kind in UNSAVED or values.get(param.name) in (None, ""):
            continue
        kept[param.name] = param.parse(values[param.name])
    for param in operation.params:
        if param.required and param.kind not in UNSAVED and param.name not in kept:
            raise ToolkitError(f"'{param.name}' is required.")
    settings = read_settings(strict=True)
    settings.setdefault("saved_options", {}).setdefault(operation.id, {})[name] = kept
    write_settings(settings)
    return name


def delete_options(operation: Operation, name: str) -> None:
    from filetoolkit.core.pipeline import pipelines_using

    users = pipelines_using(operation.id, name)
    if users:
        raise ToolkitError(f"'{name}' is used by the pipeline {', '.join(users)}. Change the pipeline first.")
    settings = read_settings(strict=True)
    tools = settings.get("saved_options", {})
    tools.get(operation.id, {}).pop(name, None)
    if not tools.get(operation.id):
        tools.pop(operation.id, None)
    write_settings(settings)


def _all() -> dict:
    saved = read_settings().get("saved_options", {})
    return saved if isinstance(saved, dict) else {}
