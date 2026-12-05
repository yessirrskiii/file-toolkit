import subprocess
import sys

import pytest

from filetoolkit.cli.main import build_parser, main
from filetoolkit.core.app_files import apply_settings, save_settings
from filetoolkit.core.base import Operation, Param, Result, ToolkitError
from filetoolkit.core.output import OutputFiles
from filetoolkit.core.pages import parse_pages, parse_ranges
from filetoolkit.core.registry import load_operations


class Sample(Operation):
    """Uses every kind of parameter, to check that the schema works end to end."""

    id = "sample"
    name = "Sample"
    description = "Test operation."
    category = "Test"
    suffix = "_sample"
    params = (
        Param("pages", "pages", "Pages", required=True),
        Param("title", "text", "Title"),
        Param("dpi", "int", "Below 100% quality", default=150, min=10, max=600),
        Param("opacity", "float", "Opacity", default=0.5),
        Param("grey_scale", "bool", "Grey", default=False),
        Param("preset", "choice", "Preset", default="ebook", choices=("screen", "ebook")),
    )

    def run(self, inputs, params, output_dir, progress):
        self.received = params
        return Result([])


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("1-3,5,8-end", [0, 1, 2, 4, 7, 8, 9]),
        (" 2 , END ", [1, 9]),
        ("3-1,1", [2, 1, 0, 0]),
    ],
)
def test_page_ranges(spec, expected):
    assert parse_pages(spec, 10) == expected


def test_page_ranges_keep_their_groups():
    assert parse_ranges("1-2,4", 10) == [[0, 1], [3]]


@pytest.mark.parametrize("spec", ["", "0", "11", "1-", "-2", "a", "1,,2", "1-2-3", "²"])
def test_bad_page_ranges(spec):
    with pytest.raises(ToolkitError):
        parse_pages(spec, 10)


def test_cli_options_come_from_the_schema(make_pdf):
    operation = Sample()
    args = vars(
        build_parser({"sample": operation}).parse_args(
            ["sample", str(make_pdf("a.pdf", [100])), "--pages", "1", "--dpi", "72", "--grey-scale"]
        )
    )
    values = {param.name: args[param.name] for param in operation.params}
    operation.execute(args["inputs"], values)
    assert operation.received == {
        "pages": "1",
        "title": None,
        "dpi": 72,
        "opacity": 0.5,
        "grey_scale": True,
        "preset": "ebook",
    }


def test_cli_help_works(capsys):
    with pytest.raises(SystemExit) as exit:
        build_parser({"sample": Sample()}).parse_args(["sample", "--help"])
    assert exit.value.code == 0
    assert "100% quality" in capsys.readouterr().out


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"pages": "1", "dpi": "many"},
        {"pages": "1", "dpi": 5},
        {"pages": "1", "dpi": 601},
        {"pages": "1", "preset": "huge"},
        {"pages": "1", "typo": 1},
    ],
)
def test_bad_params(make_pdf, params):
    with pytest.raises(ToolkitError):
        Sample().execute([make_pdf("a.pdf", [100])], params)


def test_cli_reports_missing_file(capsys):
    assert main(["merge", "nope1.pdf", "nope2.pdf"]) == 1
    assert "File not found: nope1.pdf" in capsys.readouterr().err


def test_output_files_are_all_or_nothing(tmp_path):
    with pytest.raises(ValueError):
        with OutputFiles(tmp_path) as out:
            out.new("1.txt").write_text("done")
            raise ValueError
    assert list(tmp_path.iterdir()) == []


def test_starts_without_any_optional_dependency():
    """Also fails if an operation imports its library at the top of the file."""
    code = (
        "import sys\n"
        "from filetoolkit.core.deps import DEPENDENCIES\n"
        "for dep in DEPENDENCIES.values(): sys.modules[dep.module] = None\n"
        "from filetoolkit.cli.main import main\n"
        "main(['list'])\n"
        "sys.exit(main(['merge', 'a.pdf', 'b.pdf']))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert "unavailable" in done.stdout
    assert "pip install pikepdf" in done.stdout
    assert done.returncode == 1
    assert "Merge is unavailable" in done.stderr


def test_saving_the_built_in_settings_changes_nothing():
    built_in = load_operations()
    values = {
        id: {"suffix": operation.suffix} | {param.name: param.default for param in operation.params}
        for id, operation in built_in.items()
    }
    save_settings("", values, built_in)
    operations = load_operations()
    assert apply_settings(operations) is None
    for id, operation in built_in.items():
        assert operations[id].params == operation.params
        assert operations[id].suffix == operation.suffix
