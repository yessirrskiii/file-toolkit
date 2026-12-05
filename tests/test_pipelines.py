import json

import pikepdf
import pytest

from filetoolkit.cli.main import main
from filetoolkit.core.app_files import settings_file
from filetoolkit.core.base import Cancelled, Operation, Result, ToolkitError
from filetoolkit.core.pipeline import build, delete_pipeline, load_pipelines, save_pipeline
from filetoolkit.core.registry import load_operations
from filetoolkit.core.saved_options import delete_options, save_options, saved_names, saved_values
from filetoolkit.ui.pipelines import PipelineDialog
from test_window import app, choose, wait_until_done, window  # noqa: F401


@pytest.fixture
def tools():
    return load_operations()


def saved():
    return json.loads(settings_file().read_text(encoding="utf-8"))


# Saved options


def test_saved_options_round_trip(tools):
    settings_file().write_text('{"output_dir": "C:\\\\out"}')
    name = save_options(tools["page-numbers"], " Big ", {"size": "14", "format": "", "position": "top-right"})
    assert name == "Big"
    assert saved()["output_dir"] == "C:\\out"  # the rest stays
    assert saved()["saved_options"] == {"page-numbers": {"Big": {"size": 14, "position": "top-right"}}}
    assert saved_values(tools["page-numbers"], "Big") == {"size": 14, "position": "top-right"}
    assert saved_names("page-numbers") == ["Big"]
    delete_options(tools["page-numbers"], "Big")
    assert saved_names("page-numbers") == []


def test_saved_options_mistakes(tools):
    with pytest.raises(ToolkitError, match="'dpi' must be a number"):
        save_options(tools["compress"], "x", {"dpi": "lots"})
    with pytest.raises(ToolkitError, match="'pages' is required"):
        save_options(tools["delete-pages"], "x", {"pages": ""})
    with pytest.raises(ToolkitError, match="Give the saved options a name"):
        save_options(tools["rotate"], "  ", {})
    with pytest.raises(ToolkitError, match="no saved options called 'nope'"):
        saved_values(tools["rotate"], "nope")
    settings_file().write_text("{broken")
    with pytest.raises(ToolkitError, match="There is a mistake in"):
        save_options(tools["rotate"], "x", {"angle": "180"})
    assert settings_file().read_text() == "{broken"  # not thrown away


def test_terminal_uses_saved_options(tools, make_pdf, page_widths, capsys):
    save_options(tools["delete-pages"], "First", {"pages": "1"})
    path = make_pdf("a.pdf", [100, 200, 300])
    assert main(["delete-pages", str(path), "--saved", "First"]) == 0
    assert page_widths(path.with_name("a_trimmed.pdf")) == [200, 300]
    assert main(["delete-pages", str(path), "--saved", "First", "--pages", "3"]) == 0  # typed wins
    assert page_widths(path.with_name("a_trimmed (2).pdf")) == [100, 200]
    assert main(["delete-pages", str(path), "--saved", "Other"]) == 1
    assert "no saved options called 'Other' (saved: First)" in capsys.readouterr().err


# Pipelines


def steps(*items):
    return [{"tool": tool, "saved": name} for tool, name in items]


def test_pipeline_runs_each_step(tools, make_pdf, page_widths, tmp_path):
    save_options(tools["delete-pages"], "First", {"pages": "1"})
    pipeline = build("Clean up", steps(("delete-pages", "First"), ("rotate", ""), ("page-numbers", "")), tools)
    assert pipeline.id == "clean-up"
    assert pipeline.description == "Runs Delete pages, then Rotate, then Page numbers."
    path = make_pdf("a.pdf", [100, 200, 300])
    before = path.read_bytes()
    seen = []
    result = pipeline.execute([path], {}, tmp_path / "out", lambda fraction, message: seen.append((fraction, message)))
    assert [p.name for p in result.outputs] == ["a_trimmed_rotated_numbered.pdf"]
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["a_trimmed_rotated_numbered.pdf"]
    with pikepdf.open(result.outputs[0]) as pdf:
        assert [int(page.mediabox[2]) for page in pdf.pages] == [200, 300]
        assert all(page.obj.get("/Rotate") == 90 for page in pdf.pages)
    assert path.read_bytes() == before
    fractions = [fraction for fraction, _ in seen]
    assert fractions == sorted(fractions) and fractions[-1] <= 1
    assert any(message.startswith("Rotate") for _, message in seen)


def test_pipeline_on_several_files_and_a_broken_one(tools, make_pdf, tmp_path):
    pipeline = build("Turn", steps(("rotate", ""), ("page-numbers", "")), tools)
    good = [make_pdf("a.pdf", [100]), make_pdf("b.pdf", [100])]
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"not a pdf")
    result = pipeline.execute([good[0], broken, good[1]], {}, None)
    assert [p.name for p in result.outputs] == ["a_rotated_numbered.pdf", "b_rotated_numbered.pdf"]
    assert result.outputs[0].parent == good[0].parent
    assert "1 of 3 files were skipped" in result.message
    assert "Rotate: " in result.message and "broken.pdf" in result.message


def test_merge_first(tools, make_pdf, page_widths, tmp_path):
    pipeline = build("Join", steps(("merge", ""), ("rotate", "")), tools)
    assert pipeline.min_inputs == 2 and pipeline.max_inputs is None
    result = pipeline.execute([make_pdf("a.pdf", [100]), make_pdf("b.pdf", [200])], {}, tmp_path / "out")
    assert [p.name for p in result.outputs] == ["a_merged_rotated.pdf"]
    assert page_widths(result.outputs[0]) == [100, 200]


class Nothing(Operation):
    """Like compress when the file doesn't get smaller: no file, only a message."""

    id, name, description, category, suffix = "nothing", "Nothing", "", "PDF", "_x"

    def run(self, inputs, params, output_dir, progress):
        return Result([], "No file saved.")


def test_a_last_step_without_a_file_keeps_the_one_before(tools, make_pdf, tmp_path):
    tools["nothing"] = Nothing()
    result = build("A", steps(("rotate", ""), ("nothing", "")), tools).execute([make_pdf("a.pdf", [100])], {}, tmp_path / "out")
    assert [p.name for p in result.outputs] == ["a_rotated.pdf"]
    assert result.outputs[0].parent == tmp_path / "out"
    assert result.message == "Nothing: No file saved."
    result = build("B", steps(("nothing", ""),), tools).execute([make_pdf("b.pdf", [100])], {}, tmp_path / "out")
    assert result.outputs == []


def test_cancelling_saves_nothing(tools, make_pdf, tmp_path):
    pipeline = build("Turn", steps(("rotate", ""), ("page-numbers", "")), tools)

    def progress(fraction, message):
        if message.startswith("Page numbers"):
            raise Cancelled

    with pytest.raises(Cancelled):
        pipeline.execute([make_pdf("a.pdf", [100])], {}, tmp_path / "out", progress)
    assert not any((tmp_path / "out").iterdir())


@pytest.mark.parametrize(
    "items, message",
    [
        ([], "has no steps"),
        ([("pdf-to-images", ""), ("rotate", "")], "Rotate takes PDF files, but PDF to images makes image files"),
        ([("add-password", "")], "can't be part of a pipeline"),
        ([("reorder", "")], "can't be part of a pipeline"),
        ([("delete-pages", "")], "needs its 'pages' option"),
        ([("rotate", "Missing")], "no saved options called 'Missing'"),
        ([("unknown", "")], "doesn't exist: 'unknown'"),
    ],
)
def test_pipeline_mistakes(tools, items, message):
    with pytest.raises(ToolkitError, match=message):
        save_pipeline("P", steps(*items), tools)
    assert not settings_file().exists()


def test_video_into_audio_is_fine(tools):
    assert build("Sound", steps(("compress-video", ""), ("convert-audio", "")), tools).output_kind.value == "audio or video"


def test_names(tools):
    with pytest.raises(ToolkitError, match="already a tool called Merge"):
        save_pipeline("MERGE", steps(("rotate", "")), tools)
    with pytest.raises(ToolkitError, match="at least one letter"):
        save_pipeline("!!", steps(("rotate", "")), tools)
    save_pipeline("Turn it", steps(("rotate", "")), tools)
    with pytest.raises(ToolkitError, match="already a pipeline called 'turn  IT'"):
        save_pipeline("turn  IT", steps(("rotate", "")), tools)
    save_pipeline("Spin", steps(("rotate", ""), ("rotate", "")), tools, old_name="Turn it")  # renamed
    assert saved()["pipelines"] == {"Spin": [{"tool": "rotate"}, {"tool": "rotate"}]}
    delete_pipeline("Spin")
    assert saved()["pipelines"] == {}


def test_saved_options_in_use_stay(tools):
    save_options(tools["rotate"], "Half", {"angle": "180"})
    save_pipeline("Turn", steps(("rotate", "Half")), tools)
    with pytest.raises(ToolkitError, match="used by the pipeline Turn"):
        delete_options(tools["rotate"], "Half")
    assert saved_names("rotate") == ["Half"]


def test_broken_pipelines_are_skipped(tools):
    settings_file().write_text(json.dumps({"pipelines": {"Good": [{"tool": "rotate"}], "Bad": [{"tool": "gone"}]}}))
    pipelines, problems = load_pipelines(tools)
    assert list(pipelines) == ["good"]
    assert problems == ["Step 1 of 'Bad' uses a tool that doesn't exist: 'gone'."]


def test_terminal_runs_pipelines(tools, make_pdf, capsys):
    save_pipeline("Turn twice", steps(("rotate", ""), ("rotate", "")), tools)
    assert main(["list"]) == 0
    assert "turn-twice" in capsys.readouterr().out
    assert main(["turn-twice", str(make_pdf("a.pdf", [100]))]) == 0
    assert "a_rotated_rotated.pdf" in capsys.readouterr().out


# Window


def test_window_saved_options(app, window):  # noqa: F811
    choose(window, "Page numbers")
    assert window.saved_row.isVisibleTo(window)
    window.forms["page-numbers"].fields["size"].setText("14")
    window.save_saved("Big")
    assert window.saved.currentText() == "Big"
    assert window.status.text() == "Saved the options as Big."

    window.forms["page-numbers"].fields["size"].setText("9")
    window.use_saved("")  # the first item, "Choose…", does nothing
    assert window.forms["page-numbers"].values()["size"] == "9"
    window.use_saved("Big")
    assert window.forms["page-numbers"].values()["size"] == "14"
    assert window.forms["page-numbers"].values()["format"] == "{page}"  # not saved: the default

    choose(window, "Rotate")
    assert window.saved.count() == 1  # only "Choose…"
    choose(window, "Reorder")
    assert not window.saved_row.isVisibleTo(window)
    choose(window, "Page numbers")
    window.delete_saved("Big")
    assert window.saved.count() == 1


def test_window_pipelines(app, window, make_pdf):  # noqa: F811
    dialog = PipelineDialog(window.tools())
    dialog.name.setText("Turn and number")
    first = dialog.rows.itemAt(0).widget()
    first.tool.setCurrentIndex(first.tool.findData("rotate"))
    dialog.add_step("page-numbers")
    dialog.save()
    assert dialog.changed
    assert dialog.message.text().startswith("Saved.")
    assert dialog.pipelines.currentItem().text() == "Turn and number"

    window.reload_settings("Pipelines saved.")
    choose(window, "Turn and number")
    assert window.operation.description == "Runs Rotate, then Page numbers."
    assert not window.saved_row.isVisibleTo(window)
    window.add_files([make_pdf("a.pdf", [100]), make_pdf("b.pdf", [100])])
    assert window.run_button.isEnabled()
    window.run_button.click()
    wait_until_done(app, window)
    assert window.status.text() == "Created 2 files"

    again = PipelineDialog(window.tools())  # shows what was saved
    again.pipelines.setCurrentRow(1)
    assert again.steps() == [{"tool": "rotate", "saved": ""}, {"tool": "page-numbers", "saved": ""}]
    again.delete()
    window.reload_settings("Pipelines saved.")
    assert window.operation.id != "turn-and-number"
    assert "turn-and-number" not in window.operations


def test_settings_screen_leaves_out_pipelines(app, window, tools):  # noqa: F811
    save_pipeline("Turn", steps(("rotate", "")), tools)
    window.reload_settings()
    assert "turn" in window.operations
    assert "turn" not in window.tools()


def test_saved_options_leave_a_typed_password(app, window):  # noqa: F811
    choose(window, "Add password")
    form = window.forms["add-password"]
    form.fields["password"].setText("secret")
    window.save_saved("Mine")
    assert "password" not in saved()["saved_options"]["add-password"]["Mine"]
    window.use_saved("Mine")
    assert form.values()["password"] == "secret"
