"""Page ranges such as "1-3,5,8-end"."""

from filetoolkit.core.base import ToolkitError


def parse_ranges(spec: str, page_count: int) -> list[list[int]]:
    """Return one list of page indexes (starting at 0) per comma-separated part.

    Order and repeats are kept, and "5-1" counts down, so this also works for reordering.
    """
    return [_parse_part(part.strip().lower(), page_count) for part in spec.split(",")]


def parse_pages(spec: str, page_count: int) -> list[int]:
    """Like parse_ranges, but as a single list."""
    return [page for pages in parse_ranges(spec, page_count) for page in pages]


def _parse_part(part: str, page_count: int) -> list[int]:
    first, dash, last = part.partition("-")
    start = _page_number(first, part, page_count)
    end = _page_number(last, part, page_count) if dash else start
    step = 1 if end >= start else -1
    return [number - 1 for number in range(start, end + step, step)]


def _page_number(text: str, part: str, page_count: int) -> int:
    text = text.strip()
    if text == "end":
        return page_count
    if not (text.isascii() and text.isdigit()):
        raise ToolkitError(f"'{part}' is not a page range. Example: 1-3,5,8-end")
    number = int(text)
    if not 1 <= number <= page_count:
        raise ToolkitError(f"Page {number} does not exist. The PDF has {page_count} page(s).")
    return number
