import pytest

from filetoolkit.core.base import Cancelled, ToolkitError
from filetoolkit.operations.merge import Merge


def test_keeps_input_order_and_leaves_inputs_alone(make_pdf, page_widths):
    first, second = make_pdf("a.pdf", [100, 101]), make_pdf("b.pdf", [200])
    before = first.read_bytes(), second.read_bytes()

    result = Merge().execute([second, first])

    assert [path.name for path in result.outputs] == ["b_merged.pdf"]
    assert page_widths(result.outputs[0]) == [200, 100, 101]
    assert (first.read_bytes(), second.read_bytes()) == before


def test_second_run_does_not_overwrite(make_pdf):
    inputs = [make_pdf("a.pdf", [100]), make_pdf("b.pdf", [200])]
    first = Merge().execute(inputs).outputs[0]
    second = Merge().execute(inputs).outputs[0]
    assert (first.name, second.name) == ("a_merged.pdf", "a_merged (2).pdf")
    assert first.exists()


def test_password_protected_input(make_pdf):
    inputs = [make_pdf("a.pdf", [100]), make_pdf("secret.pdf", [200], password="test")]
    with pytest.raises(ToolkitError, match="secret.pdf is password-protected"):
        Merge().execute(inputs)


def test_damaged_input_leaves_no_files(make_pdf, tmp_path):
    good, bad = make_pdf("a.pdf", [100]), tmp_path / "bad.pdf"
    bad.write_text("not a pdf")
    with pytest.raises(ToolkitError, match="bad.pdf is damaged"):
        Merge().execute([good, bad], output_dir=tmp_path / "out")
    assert list((tmp_path / "out").iterdir()) == []


def test_cancel_leaves_no_files(make_pdf, tmp_path):
    def cancel_at_end(fraction, message):
        if fraction == 1:
            raise Cancelled

    inputs = [make_pdf("a.pdf", [100]), make_pdf("b.pdf", [200])]
    with pytest.raises(Cancelled):
        Merge().execute(inputs, output_dir=tmp_path / "out", progress=cancel_at_end)
    assert list((tmp_path / "out").iterdir()) == []


def test_needs_two_files(make_pdf):
    with pytest.raises(ToolkitError, match="at least 2"):
        Merge().execute([make_pdf("a.pdf", [100])])
