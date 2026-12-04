"""Finds every operation in filetoolkit/operations. Nothing has to be registered by hand."""

import pkgutil
from importlib import import_module

from filetoolkit import operations
from filetoolkit.core.base import Operation


def load_operations() -> dict[str, Operation]:
    found: dict[str, Operation] = {}
    for info in pkgutil.iter_modules(operations.__path__):
        module = import_module(f"{operations.__name__}.{info.name}")
        for item in vars(module).values():
            is_operation = isinstance(item, type) and issubclass(item, Operation)
            if not is_operation or item.__module__ != module.__name__:
                continue
            if item.id in found:
                raise RuntimeError(f"Two operations use the id '{item.id}'.")
            found[item.id] = item()
    return found
