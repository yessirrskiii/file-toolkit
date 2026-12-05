import time

import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from filetoolkit.core import deps
from filetoolkit.core.app_files import settings_file
from filetoolkit.ui.widgets import OptionsForm
from filetoolkit.ui.window import Window
from test_core import Sample


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    window = Window()
    yield window
    window.close()


def choose(window, name):
    item = next(
        window.sidebar.item(row)
        for row in range(window.sidebar.count())
        if window.sidebar.item(row).text().strip() == name
    )
    window.sidebar.setCurrentItem(item)


def wait_until_done(app, window):
    deadline = time.monotonic() + 20
    while window.progress.isVisibleTo(window):
        app.processEvents()
        assert time.monotonic() < deadline


def test_merge_dropped_files(app, window, make_pdf, page_widths):
    choose(window, "Merge")
    assert not window.run_button.isEnabled()

    data = QMimeData()
    data.setUrls(
        [QUrl.fromLocalFile(str(make_pdf(name, [width]))) for name, width in (("a.pdf", 100), ("b.pdf", 200))]
    )
    buttons, keys = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    window.files.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, buttons, keys))
    window.run_button.click()
    wait_until_done(app, window)

    assert window.status.text() == "Created a_merged.pdf"
    assert page_widths(window.outputs[0]) == [100, 200]
    assert window.folder_button.isVisibleTo(window)


def drag(window, items, start_row, end_row, offset):
    """Drag a row with the mouse and drop it at an offset from the middle of another one."""
    handle = window.windowHandle()
    left, no_keys = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier

    def position(row):
        return items.viewport().mapTo(window, items.visualItemRect(items.item(row)).center())

    start, end = position(start_row), position(end_row) + offset

    def drop():  # Qt waits inside the drag, so a timer has to finish it
        for step in range(1, 6):
            QTest.mouseMove(handle, start + (end - start) * step / 5)
        QTest.mouseRelease(handle, left, no_keys, end)

    QTimer.singleShot(400, drop)
    QTest.mousePress(handle, left, no_keys, start)
    QTest.mouseMove(handle, start + QPoint(0, 15))
    QTest.mouseMove(handle, start + QPoint(0, 30))
    QTest.qWait(600)


def test_drag_rows_to_change_the_order(app, window, make_pdf):
    choose(window, "Merge")
    window.add_files([make_pdf(name, [100]) for name in ("a.pdf", "b.pdf", "c.pdf")])
    window.show()
    QTest.qWait(50)
    drag(window, window.files, 0, 2, QPoint(0, 25))
    assert [path.name for path in window.files.paths()] == ["b.pdf", "c.pdf", "a.pdf"]


def test_drag_thumbnails_to_reorder_pages(app, window, make_pdf, page_widths):
    choose(window, "Reorder")
    window.add_files([make_pdf("a.pdf", [101, 102, 103])])
    window.show()
    pages = window.forms["reorder"].fields["order"]
    deadline = time.monotonic() + 10
    while any(pages.item(row).icon().isNull() for row in range(3)):
        app.processEvents()
        time.sleep(0.01)  # unlike QTest.qWait, this lets the rendering thread run
        assert time.monotonic() < deadline

    drag(window, pages, 0, 2, QPoint(-50, 0))  # to the left edge of page 3
    assert pages.value() == "2,1,3"
    window.run_button.click()
    wait_until_done(app, window)
    assert page_widths(window.outputs[0]) == [102, 101, 103]


def test_reorder_shows_a_damaged_file(window, tmp_path):
    choose(window, "Reorder")
    bad = tmp_path / "bad.pdf"
    bad.write_text("not a pdf")
    window.add_files([bad])
    assert "bad.pdf is damaged" in window.status.text()
    assert not window.run_button.isEnabled()


def test_errors_are_shown(app, window, make_pdf):
    choose(window, "Compress")
    window.add_files([make_pdf("secret.pdf", [100], password="test")])
    window.run_button.click()
    wait_until_done(app, window)
    assert window.status.text() == "secret.pdf is password-protected. Use Remove password first."


def test_cancel(app, window, make_pdf, tmp_path):
    choose(window, "Merge")
    window.add_files([make_pdf("a.pdf", [100]), make_pdf("b.pdf", [200])])
    window.start()
    window.job.wait()  # finished, so this only checks that a late cancel is harmless
    window._cancel()
    wait_until_done(app, window)
    assert window.status.text() == "Created a_merged.pdf"

    window.operations["merge"].run = lambda inputs, params, output_dir, progress: [
        (time.sleep(0.01), progress(0, "")) for _ in range(1000)
    ]
    window.start()
    window._cancel()
    wait_until_done(app, window)
    assert window.status.text() == "Cancelled. Nothing was saved."


def test_wrong_files(window, make_pdf, tmp_path):
    choose(window, "Merge")
    notes = tmp_path / "notes.txt"
    notes.touch()
    window.add_files([make_pdf("a.pdf", [100]), notes, make_pdf("b.pdf", [200])])
    assert window.files.count() == 2
    assert "notes.txt" in window.status.text()

    choose(window, "Reorder")  # the only one-file tool that can't take several
    assert not window.run_button.isEnabled()
    assert "Remove the others" in window.status.text()


def test_missing_dependency(app, monkeypatch):
    monkeypatch.setattr(deps.Dependency, "installed", lambda self: False)
    window = Window()
    choose(window, "Merge")
    assert not window.run_button.isEnabled()
    assert "pip install pikepdf" in window.status.text()


def test_settings(app, tmp_path):
    settings_file().write_text(
        '{"output_dir": "C:/out", "operations": {"compress": {"preset": "screen", "suffix": "_s"}}}'
    )
    window = Window()
    assert window.forms["compress"].values()["preset"] == "screen"
    assert window.operations["compress"].suffix == "_s"
    assert "out" in window.output_dir.text()

    settings_file().write_text('{"operations": {"compress": {"preset": "tiny"}}}')
    assert "There is a mistake in" in Window().status.text()


def test_form_values_fit_the_schema(app, make_pdf):
    operation = Sample()
    form = OptionsForm(operation)
    form.fields["pages"].setText("1")
    operation.execute([make_pdf("a.pdf", [100])], form.values())
    assert operation.received == {
        "pages": "1",
        "title": None,
        "dpi": 150,
        "opacity": 0.5,
        "grey_scale": False,
        "preset": "ebook",
    }
