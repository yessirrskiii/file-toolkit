import json

from filetoolkit.cli.main import main
from filetoolkit.core.app_files import apply_settings, settings_file
from filetoolkit.core.registry import load_operations
from filetoolkit.ui.settings import SettingsDialog
from test_window import app, choose, window  # noqa: F401


def dialog(output_dir=""):
    current = load_operations()
    apply_settings(current)
    return SettingsDialog(current, load_operations(), output_dir)


def saved():
    return json.loads(settings_file().read_text(encoding="utf-8"))


def test_saves_only_changes(app, tmp_path):  # noqa: F811
    settings_file().write_text('{"presets": {"keep": "me"}}')
    screen = dialog()
    screen.output_dir.setText(f'"{tmp_path}"')  # as Windows' "Copy as path" gives it
    screen.suffixes["compress"].setText("_small")
    screen.forms["compress"].fields["preset"].setCurrentText("screen")
    screen.forms["page-numbers"].fields["size"].setText("12")
    screen.accept()
    assert screen.result() == screen.DialogCode.Accepted
    assert saved() == {
        "presets": {"keep": "me"},
        "output_dir": str(tmp_path),
        "operations": {"compress": {"suffix": "_small", "preset": "screen"}, "page-numbers": {"size": 12}},
    }

    again = dialog(str(tmp_path))  # shows what was saved
    assert again.suffixes["compress"].text() == "_small"
    assert again.forms["compress"].values()["preset"] == "screen"
    again.forms["compress"].fields["preset"].setCurrentText("ebook")  # back to the built-in one
    again.accept()
    assert saved()["operations"] == {"compress": {"suffix": "_small"}, "page-numbers": {"size": 12}}


def test_mistakes_save_nothing(app):  # noqa: F811
    for tool, change, message in (
        ("compress", lambda form: form.fields["dpi"].setText("lots"), "Compress: 'dpi' must be a number"),
        ("rotate", None, "Rotate: the ending 'a/b' can't be part of a file name."),
    ):
        screen = dialog()
        if change:
            change(screen.forms[tool])
        else:
            screen.suffixes[tool].setText("a/b")
        screen.accept()
        assert screen.result() != screen.DialogCode.Accepted
        assert message in screen.error.text()
        assert not settings_file().exists()


def test_secrets_and_page_orders_are_not_shown(app):  # noqa: F811
    screen = dialog()
    assert screen.forms["add-password"].fields == {}
    assert screen.forms["reorder"].fields == {}
    assert "text" in screen.forms["watermark"].fields


def test_restore_one_tool(app):  # noqa: F811
    settings_file().write_text('{"operations": {"rotate": {"angle": "180"}, "split": {"every": 3}}}')
    screen = dialog()
    screen.tools.setCurrentRow([screen.tools.item(row).text() for row in range(screen.tools.count())].index("Rotate"))
    screen.restore()
    assert screen.forms["rotate"].values()["angle"] == "90"
    screen.accept()
    assert saved()["operations"] == {"split": {"every": 3}}


def test_a_broken_file_can_be_fixed_here(app):  # noqa: F811
    settings_file().write_text("{not json")
    screen = SettingsDialog(load_operations(), load_operations(), "")
    screen.accept()
    assert saved() == {"output_dir": "", "operations": {}}


def test_window_uses_new_settings_at_once(app, window, make_pdf, tmp_path):  # noqa: F811
    choose(window, "Compress")
    window.forms["compress"].fields["dpi"].setText("99")  # typed, then replaced by the new defaults
    settings_file().write_text(
        json.dumps({"output_dir": str(tmp_path / "out"), "operations": {"compress": {"preset": "screen"}}})
    )
    window.reload_settings()
    assert window.forms["compress"].values()["preset"] == "screen"
    assert window.forms["compress"].values()["dpi"] == ""
    assert window.forms["compress"].isVisibleTo(window)
    assert not window.forms["merge"].isVisibleTo(window)
    assert window.output_dir.text() == str(tmp_path / "out")
    assert window.status.text() == "Settings saved."


def test_terminal_uses_the_saved_settings(app, make_pdf, capsys):  # noqa: F811
    screen = dialog()
    screen.suffixes["rotate"].setText("_turned")
    screen.accept()
    assert main(["rotate", str(make_pdf("a.pdf", [100]))]) == 0
    assert "a_turned.pdf" in capsys.readouterr().out
