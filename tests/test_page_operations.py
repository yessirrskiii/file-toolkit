import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name, OutlineItem, String

from filetoolkit.core.base import ToolkitError
from filetoolkit.operations.delete_pages import DeletePages
from filetoolkit.operations.extract_pages import ExtractPages
from filetoolkit.operations.merge import Merge
from filetoolkit.operations.reorder import Reorder
from filetoolkit.operations.rotate import Rotate
from filetoolkit.operations.split import Split


@pytest.fixture
def five_pages(make_pdf):
    return make_pdf("a.pdf", [101, 102, 103, 104, 105])


@pytest.fixture
def connected_pdf(tmp_path):
    """Three pages tied together by bookmarks, links and a form, with secrets on each page."""
    path = tmp_path / "form.pdf"
    with pikepdf.new() as pdf:
        for number in (1, 2, 3):
            page = pdf.add_blank_page(page_size=(100 + number, 500))
            page.obj.Contents = pdf.make_stream(f"% text{number}".encode())
        form = pdf.make_indirect(Dictionary(T=String("form"), Kids=Array()))
        for number, page in enumerate(pdf.pages, 1):
            field = pdf.make_indirect(
                Dictionary(
                    Type=Name.Annot,
                    Subtype=Name.Widget,
                    FT=Name.Tx,
                    T=String(f"field{number}"),
                    V=String(f"value{number}"),
                    Rect=[0, 0, 9, 9],
                    Parent=form,
                    P=page.obj,
                )
            )
            form.Kids.append(field)
            links = [
                Dictionary(
                    Type=Name.Annot,
                    Subtype=Name.Link,
                    Rect=[0, 0, 9, 9],
                    Dest=[other.obj, Name.Fit],
                )
                for other in pdf.pages
            ]
            page.obj.Annots = Array([field, *links])
        pdf.docinfo["/Title"] = "My form"
        pdf.Root.AcroForm = Dictionary(Fields=[form])
        with pdf.open_outline() as outline:
            outline.root.extend(OutlineItem(f"Chapter {n}", n - 1) for n in (1, 2, 3))
        pdf.save(path)
    return path


def found_in(path, word: str) -> list[int]:
    """Return which of word1, word2 and word3 are anywhere in the file, even if invisible."""
    with pikepdf.open(path) as pdf:
        content = b""
        for item in pdf.objects:
            if isinstance(item, pikepdf.Stream):
                content += item.read_bytes()
            elif isinstance(item, pikepdf.Object):
                content += item.unparse(resolved=True)
    return [number for number in (1, 2, 3) if f"{word}{number}".encode() in content]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, {f"a_pages_{n}.pdf": [100 + n] for n in range(1, 6)}),
        (
            {"every": 2},
            {"a_pages_1-2.pdf": [101, 102], "a_pages_3-4.pdf": [103, 104], "a_pages_5.pdf": [105]},
        ),
        (
            {"ranges": "1-3,5,4-end,5"},
            {"a_pages_1-3.pdf": [101, 102, 103], "a_pages_5.pdf": [105], "a_pages_4-5.pdf": [104, 105]},
        ),
    ],
)
def test_split(five_pages, page_widths, params, expected):
    result = Split().execute([five_pages], params)
    assert {path.name: page_widths(path) for path in result.outputs} == expected


def test_split_takes_one_option(five_pages):
    with pytest.raises(ToolkitError, match="not both"):
        Split().execute([five_pages], {"ranges": "1", "every": 2})


def test_extract_keeps_the_written_order(five_pages, page_widths):
    result = ExtractPages().execute([five_pages], {"pages": "4-end,1,1"})
    assert result.outputs[0].name == "a_extracted.pdf"
    assert page_widths(result.outputs[0]) == [104, 105, 101, 101]


def test_delete(five_pages, page_widths):
    result = DeletePages().execute([five_pages], {"pages": "4-end,1,1"})
    assert result.outputs[0].name == "a_trimmed.pdf"
    assert page_widths(result.outputs[0]) == [102, 103]


def test_delete_refuses_every_page(five_pages):
    with pytest.raises(ToolkitError, match="every page"):
        DeletePages().execute([five_pages], {"pages": "1-end"})


@pytest.mark.parametrize(
    ("operation", "params"),
    [(ExtractPages(), {"pages": "2"}), (Split(), {"ranges": "2"}), (DeletePages(), {"pages": "1,3"})],
)
def test_other_pages_are_really_gone(connected_pdf, operation, params):
    assert found_in(connected_pdf, "text") == found_in(connected_pdf, "value") == [1, 2, 3]
    output = operation.execute([connected_pdf], params).outputs[0]
    assert found_in(output, "text") == [2]
    assert found_in(output, "value") == [2]
    assert found_in(output, "Chapter ") == [2]


def test_delete_keeps_bookmarks_form_and_title(connected_pdf):
    output = DeletePages().execute([connected_pdf], {"pages": "1"}).outputs[0]
    with pikepdf.open(output) as pdf:
        assert form_values(pdf) == ["value2", "value3"]
        assert str(pdf.docinfo["/Title"]) == "My form"
        assert bookmarks(pdf) == [("Chapter 2", 0), ("Chapter 3", 1)]


def test_merge_keeps_bookmarks_and_forms(connected_pdf, five_pages):
    output = Merge().execute([five_pages, connected_pdf]).outputs[0]
    with pikepdf.open(output) as pdf:
        assert form_values(pdf) == ["value1", "value2", "value3"]
        assert bookmarks(pdf) == [("Chapter 1", 5), ("Chapter 2", 6), ("Chapter 3", 7)]


def test_rotate(five_pages):
    once = Rotate().execute([five_pages], {"pages": "2,2,5"}).outputs[0]
    assert once.name == "a_rotated.pdf"
    twice = Rotate().execute([once], {"angle": "270"}).outputs[0]
    with pikepdf.open(once) as first, pikepdf.open(twice) as second:
        assert [int(page.obj.get("/Rotate", 0)) for page in first.pages] == [0, 90, 0, 0, 90]
        assert [int(page.obj.get("/Rotate", 0)) % 360 for page in second.pages] == [270, 0, 270, 270, 0]


@pytest.mark.parametrize(
    ("order", "expected"),
    [("3,1", [103, 101, 102, 104, 105]), ("end-1", [105, 104, 103, 102, 101])],
)
def test_reorder(five_pages, page_widths, order, expected):
    output = Reorder().execute([five_pages], {"order": order}).outputs[0]
    assert output.name == "a_reordered.pdf"
    assert page_widths(output) == expected


@pytest.mark.parametrize(("order", "error"), [("1,2,1", "more than once"), ("1-end", "already")])
def test_reorder_mistakes(five_pages, order, error):
    with pytest.raises(ToolkitError, match=error):
        Reorder().execute([five_pages], {"order": order})


def test_reorder_keeps_bookmarks_and_forms(connected_pdf):
    output = Reorder().execute([connected_pdf], {"order": "3"}).outputs[0]
    with pikepdf.open(output) as pdf:
        assert form_values(pdf) == ["value1", "value2", "value3"]
        assert bookmarks(pdf) == [("Chapter 1", 1), ("Chapter 2", 2), ("Chapter 3", 0)]


def form_values(pdf):
    return [str(field.V) for group in pdf.Root.AcroForm.Fields for field in group.Kids]


def bookmarks(pdf):
    """Return the title and page index of every bookmark."""
    pages = [page.objgen for page in pdf.pages]
    with pdf.open_outline() as outline:
        return [(item.title, pages.index(item.destination[0].objgen)) for item in outline.root]
