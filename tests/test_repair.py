import pikepdf
import pytest

from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.repair import Repair


def test_damaged_file(make_pdf, page_widths):
    path = make_pdf("a.pdf", [100, 200])
    path.write_bytes(path.read_bytes()[:-30])  # the end is missing, as in a broken download
    result = Repair().execute([path])
    assert result.outputs[0].name == "a_repaired.pdf"
    assert "2 page(s)" in result.message
    assert page_widths(result.outputs[0]) == [100, 200]
    with pikepdf.open(result.outputs[0]) as pdf:
        assert pdf.is_linearized
        assert not pdf.get_warnings()


def test_healthy_file(make_pdf):
    assert Repair().execute([make_pdf("a.pdf", [100])]).message == "No damage was found."


def test_hopeless_file(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_text("not a pdf")
    with pytest.raises(ToolkitError, match="damaged or not a PDF"):
        Repair().execute([path])
