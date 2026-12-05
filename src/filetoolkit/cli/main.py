"""Command line. Every command except `list` is generated from an operation."""

import argparse
import sys
from getpass import getpass
from pathlib import Path

from filetoolkit.core import deps
from filetoolkit.core.app_files import apply_settings, start_logging
from filetoolkit.core.base import Operation, ToolkitError
from filetoolkit.core.files import expand
from filetoolkit.core.pipeline import load_pipelines
from filetoolkit.core.registry import load_operations
from filetoolkit.core.saved_options import savable, saved_values


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a Windows console can't show every name
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    start_logging()
    operations = load_operations()
    try:
        default_output_dir = apply_settings(operations)
    except ToolkitError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    pipelines, problems = load_pipelines(operations)
    operations |= pipelines
    args = vars(build_parser(operations).parse_args(argv))
    command = args.pop("command")
    if command == "list":
        print_operations(operations)
    for problem in problems:  # shown with list too, which is where people look for pipelines
        print(f"Warning: {problem}", file=sys.stderr)
    if command == "list":
        return 0

    inputs = args.pop("inputs")
    output_dir = args.pop("output_dir") or default_output_dir
    saved = args.pop("saved", None)
    try:
        if saved:  # options typed in the command win
            for name, value in saved_values(operations[command], saved).items():
                if args[name] is None:
                    args[name] = value
        inputs = expand(inputs, operations[command].input_kind)
        for param in operations[command].params:
            if param.kind == "password" and args[param.name] is None:
                args[param.name] = ask_password(param)
        for param in operations[command].params:
            if param.required and args[param.name] is None:
                raise ToolkitError(f"--{param.name.replace('_', '-')} is required.")
        result = operations[command].execute(inputs, args, output_dir, show_progress)
    except (ToolkitError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    for path in result.outputs:
        print(f"Created {path}")
    if result.message:
        print(result.message)
    return 0


def build_parser(operations: dict[str, Operation]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="filetoolkit", description="Local file toolkit")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    commands.add_parser("list", help="Show all operations and whether they are available.")
    for operation in operations.values():
        command = commands.add_parser(
            operation.id, help=operation.description, description=operation.description
        )
        command.add_argument(
            "inputs", nargs="+", type=Path, metavar="file", help=f"{operation.input_kind.value} file or folder"
        )
        command.add_argument(
            "-o", "--output-dir", type=Path, help="Output folder (default: next to the first file)"
        )
        if savable(operation):
            command.add_argument("--saved", metavar="NAME", help="Use options saved in the window under this name")
        for param in operation.params:
            add_option(command, param, savable(operation))
    return parser


def add_option(command: argparse.ArgumentParser, param, savable: bool) -> None:
    # Values stay as text here: Param.parse checks them, the same way as for the GUI.
    text = param.help if param.default is None else f"{param.help} (default: {param.default})"
    options = {"dest": param.name, "help": text.replace("%", "%%"), "required": param.required}
    if param.kind == "password" or savable:
        # main() asks for passwords, so they stay out of the command history.
        # Other options can come from --saved, so main() checks them once that is applied.
        options["required"] = False
    if param.kind == "bool":
        options["action"] = argparse.BooleanOptionalAction
    elif param.kind == "choice":
        options["choices"] = param.choices
    command.add_argument(f"--{param.name.replace('_', '-')}", **options)


def ask_password(param) -> str:
    password = getpass("Password: ")
    if param.confirm and getpass("Repeat the password: ") != password:
        raise ToolkitError("The two passwords are different.")
    return password


def print_operations(operations: dict[str, Operation]) -> None:
    for operation in operations.values():
        missing = deps.missing(operation.requires)
        status = "unavailable" if missing else "available"
        print(f"{operation.id:<16}{status:<13}{operation.description}")
        for dep in missing:
            print(f"{'':<16}{dep.hint}")


def show_progress(fraction: float, message: str) -> None:
    if sys.stderr.isatty():
        print(f"{fraction:>4.0%}  {message}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
