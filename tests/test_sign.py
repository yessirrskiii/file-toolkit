from datetime import date

import pikepdf
import pytest
from PIL import Image, ImageDraw
from PySide6.QtCore import QPointF

from filetoolkit.core.base import ToolkitError
from filetoolkit.core.pdfium import open_document, picture
from filetoolkit.operations.sign import Sign, preview
from filetoolkit.ui.widgets import OptionsForm
from test_stamps import ink, texts
from test_window import app  # noqa: F401


@pytest.fixture
def signature(tmp_path):
    """A black scribble on white paper, like a scan."""
    path = tmp_path / "signature.jpg"
    image = Image.new("RGB", (400, 100), (250, 250, 248))
    ImageDraw.Draw(image).line([(10, 80), (100, 20), (200, 80), (390, 20)], fill="black", width=8)
    image.save(path)
    return path


def test_sign_last_page(make_pdf, signature):
    path = make_pdf("a.pdf", [400, 400])
    params = {"image": str(signature), "text": "Ann Smith {date}"}
    output = Sign().execute([path], params).outputs[0]
    assert output.name == "a_signed.pdf"
    assert texts(output) == ["", f"Ann Smith {date.today().isoformat()}"]
    assert ink(output, 0)[1] is None
    (width, height), (left, top, right, bottom) = ink(output, 1)
    assert 25 <= width - right <= 35 and 25 <= height - bottom <= 32  # bottom right
    assert abs((right - left) - 5 * 72 / 2.54) < 4  # 5 cm wide


def test_white_paper_is_removed(make_pdf, signature):
    path = make_pdf("a.pdf", [400])
    for clear, paper in ((True, 255), (False, 250)):
        params = {"image": str(signature), "position": "top-left", "clear_white": clear}
        output = Sign().execute([path], params, output_dir=path.parent / str(clear)).outputs[0]
        with open_document(output) as pdf:
            assert picture(pdf, 0, 1).getpixel((32, 32))[0] == paper


def test_sign_mistakes(make_pdf, signature):
    path = make_pdf("a.pdf", [150])
    for params, error in (
        ({}, "'image' is required"),
        ({"image": str(signature)}, "doesn't fit on page 1 of a.pdf"),
        ({"image": str(signature), "width": 1, "text": "日本"}, "日"),
    ):
        with pytest.raises(ToolkitError, match=error):
            Sign().execute([path], params)


def test_exact_place(make_pdf, signature):
    path = make_pdf("a.pdf", [400])
    params = {"image": str(signature), "x": 2, "y": 3, "width": 4, "clear_white": False}
    output = Sign().execute([path], params).outputs[0]
    _, (left, top, right, _) = ink(output)
    assert abs(left - 2 * 72 / 2.54) <= 1.5 and abs(top - 3 * 72 / 2.54) <= 1.5
    assert abs((right - left) - 4 * 72 / 2.54) <= 2


@pytest.mark.parametrize("rotation", [90, 270])
def test_exact_place_on_turned_page(make_pdf, signature, rotation):
    """x and y are measured on the page as the reader sees it."""
    path = make_pdf("a.pdf", [600])
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.pages[0].obj.Rotate = rotation
        pdf.save(path)
    output = Sign().execute([path], {"image": str(signature), "x": 1, "y": 1, "width": 3, "clear_white": False}).outputs[0]
    (width, height), (left, top, right, bottom) = ink(output)
    assert (width, height) == (500, 600)
    assert abs(left - 28) <= 3 and abs(top - 28) <= 3 and right - left > bottom - top


def test_exact_place_mistakes(make_pdf, signature):
    path = make_pdf("a.pdf", [400])
    for params, error in (
        ({"x": 1}, "both x and y"),
        ({"x": 12, "y": 1}, "past the edge of page 1 of a.pdf"),
        ({"x": 1, "y": -1}, "at least 0"),
    ):
        with pytest.raises(ToolkitError, match=error):
            Sign().execute([path], {"image": str(signature), **params})


def test_preview_is_see_through(signature):
    picture = preview({"image": str(signature), "text": "Ann", "width": 5, "clear_white": True}, 2)
    assert abs(picture.width - 2 * 5 * 72 / 2.54) <= 2
    assert picture.getpixel((1, 1))[3] == 0
    assert min(picture.getchannel("A").getextrema()) == 0 and max(picture.getchannel("A").getextrema()) == 255


def test_place_by_hand(app, make_pdf, signature, monkeypatch):  # noqa: F811
    from filetoolkit.ui.place import PlaceDialog

    path = make_pdf("a.pdf", [400, 600])
    form = OptionsForm(Sign())
    shown = []

    def drag(dialog):
        shown.append(dialog)
        dialog.signature.setPos(QPointF(-50, 72 / 2.54 * 4))  # past the left edge
        dialog.width_box.setValue(3)
        return True

    monkeypatch.setattr(form, "open_dialog", drag)
    monkeypatch.setattr("filetoolkit.ui.widgets.QMessageBox.warning", lambda *args: None)
    form.place_by_hand()  # no file yet: a message, not a dialog
    assert not shown
    form.set_file(path)
    form.fields["image"].path.setText(str(signature))
    form.fields["pages"].setText("1-end")
    form.fields["clear_white"].setChecked(False)  # so that the paper shows where the picture is
    form.place_by_hand()
    dialog = shown[0]
    assert isinstance(dialog, PlaceDialog)
    assert dialog.page_rect.width() == 400  # page 1, the first to sign
    values = form.values()
    assert (values["x"], values["y"], values["width"]) == ("0", "4", "3")
    output = Sign().execute([path], {**form.values()}).outputs[0]
    _, (left, top, _, _) = ink(output, 1)
    assert left <= 1 and abs(top - 4 * 72 / 2.54) <= 1.5
