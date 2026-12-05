import pikepdf
import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent

from filetoolkit.cli.main import main
from filetoolkit.core.base import Cancelled, ToolkitError
from filetoolkit.operations.remove_password import RemovePassword
from filetoolkit.operations.reorder import Reorder
from filetoolkit.operations.rotate import Rotate
from test_window import app, choose, wait_until_done, window  # noqa: F401


@pytest.fixture
def three(make_pdf, tmp_path):
    """Two good PDFs and a damaged one."""
    bad = tmp_path / "b.pdf"
    bad.write_text("not a pdf")
    return [make_pdf("a.pdf", [100]), bad, make_pdf("c.pdf", [300])]


def rotation(path):
    with pikepdf.open(path) as pdf:
        return int(pdf.pages[0].obj.get("/Rotate", 0))


def test_one_result_per_file(three, tmp_path):
    before = [path.read_bytes() for path in three]
    result = Rotate().execute(three)
    assert [path.name for path in result.outputs] == ["a_rotated.pdf", "c_rotated.pdf"]
    assert [rotation(path) for path in result.outputs] == [90, 90]
    assert result.message.splitlines() == ["1 of 3 files were skipped:", "b.pdf is damaged or not a PDF."]
    assert [path.read_bytes() for path in three] == before


def test_every_file_failing_is_an_error(tmp_path):
    bad = [tmp_path / "x.pdf", tmp_path / "y.pdf"]
    for path in bad:
        path.write_text("nope")
    with pytest.raises(ToolkitError, match="x.pdf is damaged.*\n.*y.pdf is damaged"):
        Rotate().execute(bad)


def test_results_go_next_to_their_own_files(make_pdf, tmp_path):
    first = make_pdf("a.pdf", [100])
    (tmp_path / "other").mkdir()
    second = make_pdf("other/a.pdf", [200])
    assert Rotate().execute([first, second]).outputs == [
        tmp_path / "a_rotated.pdf",
        tmp_path / "other" / "a_rotated.pdf",
    ]
    together = Rotate().execute([first, second], output_dir=tmp_path / "out").outputs
    assert [path.name for path in together] == ["a_rotated.pdf", "a_rotated (2).pdf"]


def test_cancel_keeps_nothing(make_pdf, tmp_path):
    files = [make_pdf(f"{name}.pdf", [100]) for name in "abc"]

    def stop(fraction, message):
        if fraction >= 0.5:  # after the first file is saved
            raise Cancelled

    with pytest.raises(Cancelled):
        Rotate().execute(files, progress=stop)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["a.pdf", "b.pdf", "c.pdf"]


def test_progress_names_each_file(make_pdf):
    seen = []
    files = [make_pdf("a.pdf", [100]), make_pdf("c.pdf", [100])]
    Rotate().execute(files, progress=lambda fraction, message: seen.append((fraction, message)))
    assert seen[0] == (0, "a.pdf")
    assert (0.5, "c.pdf") in seen
    assert all(0 <= fraction <= 1 for fraction, _ in seen)


def test_one_password_for_several_files(make_pdf):
    files = [make_pdf(f"{name}.pdf", [100], password="pw") for name in "ab"]
    assert len(RemovePassword().execute(files, {"password": "pw"}).outputs) == 2


def test_reorder_takes_one_file(make_pdf):
    with pytest.raises(ToolkitError, match="one file at a time"):
        Reorder().execute([make_pdf("a.pdf", [100, 200]), make_pdf("b.pdf", [100, 200])], {"order": "2"})


def test_folders_in_the_terminal(make_pdf, tmp_path, capsys):
    folder = tmp_path / "scans"
    folder.mkdir()
    for name in ("B.pdf", "a.pdf"):
        make_pdf(f"scans/{name}", [100])
    (folder / "notes.txt").write_text("not a PDF")
    (folder / "inner").mkdir()
    make_pdf("scans/inner/c.pdf", [100])
    assert main(["rotate", str(folder), "-o", str(tmp_path / "out")]) == 0
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["B_rotated.pdf", "a_rotated.pdf"]
    assert "a_rotated.pdf" in capsys.readouterr().out.splitlines()[0]  # in name order

    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["rotate", str(empty)]) == 1
    assert f"The folder {empty} has no PDF files." in capsys.readouterr().err


def drop(window, paths):  # noqa: F811
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    buttons, keys = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    window.files.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, buttons, keys))


def test_window_runs_several_files(app, window, make_pdf, tmp_path):  # noqa: F811
    choose(window, "Rotate")
    drop(window, [make_pdf("a.pdf", [100]), make_pdf("c.pdf", [100])])
    assert window.files.count() == 2
    assert window.run_button.isEnabled()
    window.run_button.click()
    wait_until_done(app, window)
    assert window.status.text() == "Created 2 files"
    assert window.folder_button.isVisibleTo(window)


def test_window_takes_folders(window, make_pdf, tmp_path):  # noqa: F811
    choose(window, "Compress")
    (tmp_path / "in").mkdir()
    for name in ("b.pdf", "a.pdf"):
        make_pdf(f"in/{name}", [100])
    empty = tmp_path / "empty"
    empty.mkdir()
    drop(window, [tmp_path / "in", empty])
    assert [path.name for path in window.files.paths()] == ["a.pdf", "b.pdf"]
    assert "has no PDF files" in window.status.text()
