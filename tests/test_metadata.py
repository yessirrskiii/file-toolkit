import pikepdf
import pytest

from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.edit_metadata import EditMetadata


@pytest.fixture(params=[False, True], ids=["old list only", "with XMP"])
def described_pdf(request, make_pdf):
    path = make_pdf("a.pdf", [100])
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.docinfo["/Title"] = "Old title"
        pdf.docinfo["/Author"] = "Old author"
        pdf.docinfo["/Creator"] = "Old program"
        if request.param:
            with pdf.open_metadata() as xmp:
                xmp.load_from_docinfo(pdf.docinfo)
        pdf.save(path)
    return path


def details(path):
    with pikepdf.open(path) as pdf:
        old = {key: str(value) for key, value in pdf.docinfo.items() if key != "/Producer"}
        xmp = None
        if "/Metadata" in pdf.Root:
            with pdf.open_metadata() as data:
                xmp = data.get("dc:title"), data.get("dc:creator")
    return old, xmp


def test_change_some_details(described_pdf):
    had_xmp = details(described_pdf)[1] is not None
    output = EditMetadata().execute([described_pdf], {"title": "Perché no", "keywords": "a, b"}).outputs[0]
    assert output.name == "a_edited.pdf"
    old, xmp = details(output)
    assert old == {
        "/Title": "Perché no",
        "/Author": "Old author",
        "/Creator": "Old program",
        "/Keywords": "a, b",
    }
    assert xmp == (("Perché no", ["Old author"]) if had_xmp else None)


def test_change_author(described_pdf):
    old, xmp = details(EditMetadata().execute([described_pdf], {"author": "Me"}).outputs[0])
    assert old["/Author"] == "Me"
    assert xmp in (None, ("Old title", ["Me"]))


def test_remove_old_details(described_pdf):
    output = EditMetadata().execute([described_pdf], {"clear": True, "title": "New"}).outputs[0]
    assert details(output) == ({"/Title": "New"}, None)
    assert b"Old" not in output.read_bytes()


def test_remove_from_a_pdf_without_details(make_pdf):
    output = EditMetadata().execute([make_pdf("plain.pdf", [100])], {"clear": True}).outputs[0]
    assert details(output) == ({}, None)


def test_needs_a_change(described_pdf):
    with pytest.raises(ToolkitError, match="at least one"):
        EditMetadata().execute([described_pdf])
