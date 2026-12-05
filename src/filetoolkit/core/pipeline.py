"""Pipelines: several tools in a row, saved as one. Kept in settings.json under "pipelines".

{"Scan cleanup": [{"tool": "ocr"}, {"tool": "compress", "saved": "For email"}, {"tool": "page-numbers"}]}

Each step uses the tool's default options, or a set of saved options. A pipeline is an
Operation like the others, so the CLI and the window show it by themselves.
"""

import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from filetoolkit.core.app_files import UNSAVED, read_settings, write_settings
from filetoolkit.core.base import FileKind, Operation, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.saved_options import saved_values

Step = tuple[Operation, dict[str, Any]]


class Pipeline(Operation):
    category = "Pipelines"
    suffix = ""  # each step adds its own ending

    def __init__(self, name: str, steps: list[Step]):
        self.id = pipeline_id(name)
        self.name = name
        self.steps = steps
        first, last = steps[0][0], steps[-1][0]
        self.description = "Runs " + ", then ".join(operation.name for operation, _ in steps) + "."
        self.input_kind, self.output_kind = first.input_kind, last.output_kind
        self.min_inputs, self.max_inputs, self.batch = first.min_inputs, first.max_inputs, first.batch
        self.requires = tuple(dict.fromkeys(dep for operation, _ in steps for dep in operation.requires))

    def run(self, inputs, params, output_dir, progress):
        files, notes = inputs, []
        with TemporaryDirectory(prefix="filetoolkit-", ignore_cleanup_errors=True) as temp:
            for index, (operation, values) in enumerate(self.steps):
                last = index == len(self.steps) - 1

                def report(fraction: float, message: str, index=index, operation=operation) -> None:
                    text = f"{operation.name}: {message}" if message else operation.name
                    progress((index + fraction) / len(self.steps), text)

                folder = output_dir if last else Path(temp) / str(index)
                try:
                    result = operation.execute(files, values, folder, report)
                except ToolkitError as error:
                    raise ToolkitError(f"{operation.name}: {error}") from None
                if result.message:
                    notes.append(f"{operation.name}: {result.message}")
                if result.outputs:
                    files = result.outputs
                elif last and files != inputs:  # nothing new: keep the result of the step before
                    files = _copy(files, output_dir)
            outputs = [] if files == inputs else files
        return Result(outputs, " ".join(notes))  # one line, so a batch can put the file name first


def _copy(files: list[Path], output_dir: Path) -> list[Path]:
    with OutputFiles(output_dir) as out:
        for path in files:
            shutil.copyfile(path, out.new(path.name))
    return out.paths


def pipeline_id(name: str) -> str:
    """The command name: 'Scan cleanup' becomes scan-cleanup."""
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


def accepts(input_kind: FileKind, kind: FileKind) -> bool:
    """Whether a tool that takes input_kind can take files of this kind."""
    return kind == input_kind or (input_kind == FileKind.AUDIO and kind == FileKind.VIDEO)


def can_be_a_step(operation: Operation) -> bool:
    """Passwords and page orders are asked each time, so tools that need them can't be steps."""
    return not any(param.kind in UNSAVED for param in operation.params) and not isinstance(operation, Pipeline)


def pipeline_specs() -> dict[str, list[dict]]:
    """The pipelines as saved: name -> steps, each {"tool": id, "saved": name}."""
    specs = read_settings().get("pipelines", {})
    return specs if isinstance(specs, dict) else {}


def build(name: str, steps: list[dict], tools: dict[str, Operation]) -> Pipeline:
    """Check a pipeline and make it ready to run."""
    if not name.strip():
        raise ToolkitError("Give the pipeline a name.")
    if not pipeline_id(name):
        raise ToolkitError(f"The name '{name}' needs at least one letter or number.")
    if not isinstance(steps, list) or not steps:
        raise ToolkitError(f"The pipeline '{name}' has no steps.")
    ready: list[Step] = []
    for number, step in enumerate(steps, start=1):
        where = f"Step {number} of '{name}'"
        tool = step.get("tool") if isinstance(step, dict) else None
        if tool not in tools:
            raise ToolkitError(f"{where} uses a tool that doesn't exist: '{tool}'.")
        operation = tools[tool]
        if not can_be_a_step(operation):
            raise ToolkitError(f"{where}: {operation.name} can't be part of a pipeline, because it asks for a password or a page order.")
        values = saved_values(operation, step["saved"]) if step.get("saved") else {}
        for param in operation.params:
            if param.required and param.name not in values:
                raise ToolkitError(f"{where}: {operation.name} needs its '{param.name}' option. Choose saved options that have it.")
        if ready:
            before = ready[-1][0]
            if not accepts(operation.input_kind, before.output_kind):
                raise ToolkitError(
                    f"{where}: {operation.name} takes {operation.input_kind.value} files, "
                    f"but {before.name} makes {before.output_kind.value} files."
                )
        ready.append((operation, values))
    return Pipeline(name.strip(), ready)


def load_pipelines(tools: dict[str, Operation]) -> tuple[dict[str, Pipeline], list[str]]:
    """The saved pipelines, and the problems of those that can't be used."""
    pipelines, problems = {}, []
    for name, steps in pipeline_specs().items():
        try:
            pipeline = build(name, steps, tools)
            if pipeline.id in tools or pipeline.id in pipelines:
                raise ToolkitError(f"The pipeline '{name}' has the same name as another tool or pipeline.")
        except ToolkitError as error:
            problems.append(str(error))
            continue
        pipelines[pipeline.id] = pipeline
    return pipelines, problems


def save_pipeline(name: str, steps: list[dict], tools: dict[str, Operation], old_name: str = "") -> str:
    """Check and save a pipeline. Give old_name to change an existing one. Returns the name used."""
    pipeline = build(name, steps, tools)
    if pipeline.id in tools:
        raise ToolkitError(f"There is already a tool called {tools[pipeline.id].name}. Choose another name.")
    settings = read_settings(strict=True)
    specs = settings.setdefault("pipelines", {})
    specs.pop(old_name, None)
    if any(pipeline_id(other) == pipeline.id for other in specs):
        raise ToolkitError(f"There is already a pipeline called '{name.strip()}'.")
    specs[pipeline.name] = [{"tool": step["tool"], **({"saved": step["saved"]} if step.get("saved") else {})} for step in steps]
    write_settings(settings)
    return pipeline.name


def delete_pipeline(name: str) -> None:
    settings = read_settings(strict=True)
    settings.get("pipelines", {}).pop(name, None)
    write_settings(settings)


def pipelines_using(tool: str, saved: str) -> list[str]:
    return [
        name
        for name, steps in pipeline_specs().items()
        if isinstance(steps, list)
        and any(isinstance(step, dict) and step.get("tool") == tool and step.get("saved") == saved for step in steps)
    ]
