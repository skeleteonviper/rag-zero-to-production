"""Read PDF files.

A PDF only says which letter stands where on the page. It does not know what a heading or a
paragraph is, so we find that out from the size of the letters and the space between the lines.

Known limit: a page with two columns of text is read from left to right over both columns.
"""

import logging
import re
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from statistics import median
from typing import Any

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdftypes import resolve1
from pdfplumber.page import Page
from pdfplumber.pdf import PDF
from pdfplumber.utils.exceptions import PdfminerException

from handbook_assistant.documents.opening import open_document
from handbook_assistant.documents.sections import (
    Outline,
    Section,
    count_header_rows,
    describe_table,
)
from handbook_assistant.errors import DocumentError

logger = logging.getLogger(__name__)
# The library also reports small mistakes in files that people cannot repair.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

HEADING_SIZE = 1.15  # letters at least this much larger than normal text
HEADING_LENGTH = 120  # longer lines are not headings
PARAGRAPH_SPACE = 1.5  # a space this much larger than usual starts a paragraph
SMALLEST_LETTERS = 2  # nobody can read smaller ones. Usual are 9 to 12
PAGE_EDGE = 0.12  # the part at the top and bottom where page numbers and repeated titles stand

NO_TEXT = (
    "It has no text that a computer can read. It is probably a scan, so a photo of each page. "
    "Use the original file, or a program that recognises text (OCR)."
)


@dataclass(frozen=True)
class Line:
    """One line of text, or a whole table, at its place on the page."""

    page: int
    top: float
    bottom: float
    text: str
    size: float = 0
    at_edge: bool = False
    table: tuple[tuple[str, ...], ...] = ()


def read_pdf(path: Path) -> list[Section]:
    """Return one section per heading, with the page of every paragraph."""
    try:
        with (
            _noticed_damage() as damage,
            open_document(path) as file,
            pdfplumber.open(file) as document,
        ):
            hidden_on: list[int] = []  # the pages with text that we leave out
            pages = [_read_page(page, hidden_on) for page in document.pages]
            _check_all_pages_found(document)
            lost = damage or any(_has_lost_part(page) for page in document.pages)
    except (DocumentError, OSError):
        raise  # these already say what is wrong
    except Exception as error:
        if isinstance(error, PdfminerException) and isinstance(error.args[0], PDFPasswordIncorrect):
            raise DocumentError("It is protected with a password.") from None
        # Damaged files cause many kinds of errors in the library, without a common type.
        raise DocumentError("It is damaged or not a real PDF file.") from None

    if lost:
        logger.warning("%s: a part of the file is damaged. Some text may be missing.", path.name)
    if hidden_on:
        logger.warning(
            "%s: page %s has text that is too small or beside the page, which we left out.",
            path.name,
            ", ".join(map(str, hidden_on)),
        )
    unreadable = [str(number) for number, lines in enumerate(pages, 1) if _has_unreadable(lines)]
    if unreadable:
        logger.warning(
            "%s: some letters on page %s have no known meaning, so search cannot find that text.",
            path.name,
            ", ".join(unreadable),
        )
    empty = [number for number, lines in enumerate(pages, 1) if not lines]
    if len(empty) == len(pages):
        if hidden_on:
            raise DocumentError("It has only text that is too small or beside the page.")
        raise DocumentError(NO_TEXT)
    if empty:
        # It may only be a picture on the cover, but it may also be a scanned contract.
        logger.warning(
            "%s: found no text on page %s. If there is something to read, search cannot find it.",
            path.name,
            ", ".join(map(str, empty)),
        )
    lines = _without_repeated_lines(pages)
    if not lines:
        raise DocumentError(NO_TEXT)  # there were only page numbers
    return _find_structure(lines)


@contextmanager
def _noticed_damage() -> Iterator[list[logging.LogRecord]]:
    """Collect the warnings of the library about data that it had to leave out."""
    damage: list[logging.LogRecord] = []

    def collect(record: logging.LogRecord) -> bool:
        damage.append(record)
        return False  # do not show it, because our own warning names the file

    source = logging.getLogger("pdfminer.pdftypes")
    source.setLevel(logging.WARNING)
    source.addFilter(collect)
    try:
        yield damage
    finally:
        source.removeFilter(collect)


def _check_all_pages_found(document: PDF) -> None:
    """The file says how many pages it has. In a damaged file, the library may find fewer."""
    expected = resolve1(resolve1(document.doc.catalog["Pages"]).get("Count"))
    if isinstance(expected, int) and expected > len(document.pages):
        raise DocumentError(f"It is damaged: only {len(document.pages)} of {expected} pages exist.")


def _has_lost_part(page: Page) -> bool:
    """A page can keep its text in several parts. The library leaves out one it cannot unpack."""
    parts = [resolve1(part) for part in page.page_obj.contents]
    # Even an empty part has a few bytes when it is compressed. That is not damage.
    return any(
        part is None or (resolve1(part.get("Length", 0)) > 20 and not part.get_data())
        for part in parts
    )


def _has_unreadable(lines: list[Line]) -> bool:
    """An unknown sign alone is normal, but inside a word, or several together, it is not."""
    sign = r"\(cid:\d+\)"
    pattern = re.compile(rf"\w{sign}|{sign}\w|({sign}\s*){{2}}")
    texts = [line.text for line in lines]
    texts += [cell for line in lines for row in line.table for cell in row]
    return any(pattern.search(text) for text in texts)


def _read_page(whole: Page, hidden_on: list[int]) -> list[Line]:
    """Return the lines and tables of a page, from top to bottom."""

    areas = _shown_areas(whole)
    unit = resolve1(whole.page_obj.attrs.get("UserUnit", 1))  # large plans count in larger steps

    def is_visible(item: dict[str, Any]) -> bool:
        """Somebody may have hidden an order to the model where no person sees it.

        Invisible or white letters stay: a scan with recognised text is made that way, and white is
        normal on a dark background.
        """
        if item["object_type"] != "char":
            return True
        inside = all(
            item["x1"] > x0 and item["x0"] < x1 and item["bottom"] > top and item["top"] < bottom
            for x0, top, x1, bottom in areas
        )
        # In a text that is turned, the height of a letter is in the other direction.
        size = item["size"] if item["upright"] else max(item["width"], item["height"])
        # Some old programs write size 1, and make the letters large in another place. Then a
        # letter is wider than its size, which is rare otherwise.
        is_small = size * unit < SMALLEST_LETTERS and item["width"] <= size * 1.2
        return bool(inside and not is_small)

    page = whole.filter(is_visible)
    if any(not char["text"].isspace() and not is_visible(char) for char in whole.chars):
        hidden_on.append(whole.page_number)
    found = []
    cells = []
    for table in page.find_tables():
        rows = tuple(tuple(cell or "" for cell in row) for row in table.extract())
        text = " ".join(cell for row in rows for cell in row).strip()
        if text:  # some "tables" are only empty frames
            _check_letters(text)
            cells += table.cells
            found.append(Line(page.page_number, table.bbox[1], table.bbox[3], "", table=rows))

    def is_outside(item: dict[str, Any]) -> bool:
        """Text in a cell is already in the table, but text beside the table is not."""
        x, y = (item["x0"] + item["x1"]) / 2, (item["top"] + item["bottom"]) / 2
        return not any(x0 <= x < x1 and top <= y < bottom for x0, top, x1, bottom in cells)

    lines = page.filter(is_outside).extract_text_lines()
    _check_letters(" ".join(line["text"] for line in lines))
    for line in lines:
        text = line["text"]
        middle = (line["top"] + line["bottom"]) / 2
        edge = middle < page.height * PAGE_EDGE or middle > page.height * (1 - PAGE_EDGE)
        size = median(char["size"] for char in line["chars"])
        found.append(Line(page.page_number, line["top"], line["bottom"], text, size, edge))

    whole.close()  # frees memory, which matters for long documents
    return sorted(found, key=lambda line: line.top)


def _shown_areas(page: Page) -> list[tuple[float, float, float, float]]:
    """Return the page, and the part of it that is shown, where the letters of the library are.

    On a page that is turned, the library turns the letters, but not the place of this part.
    """
    left, top, right, bottom = page.mediabox
    x0, y0, x1, y1 = page.cropbox
    if page.rotation in (180, 270):
        x0, x1 = left + right - x1, left + right - x0
    if page.rotation in (90, 180):
        y0, y1 = top + bottom - y1, top + bottom - y0
    return [(left, top, right, bottom), (x0, y0, x1, y1)]


def _check_letters(text: str) -> None:
    """Refuse a page or table where most letters have no known meaning, such as "(cid:12)".

    A few of them are normal, for example an unusual sign in front of a list.
    """
    if text.count("(cid:") > len(text.split()) / 2:
        raise DocumentError(
            "Its letters cannot be read, because the file does not say what they mean. "
            "Create the PDF again from the original file."
        )


def _without_repeated_lines(pages: list[list[Line]]) -> list[Line]:
    """Leave out page numbers and titles that are repeated on most pages."""
    normal = _normal_size([line for lines in pages for line in lines])

    def pattern(line: Line) -> tuple[int, str]:
        text = line.text
        if line.size < normal * HEADING_SIZE:  # "Chapter 2" on page 2 is a heading, and stays
            # "Page 2 of 4" becomes "Page # of #". Other numbers stay, because they are content.
            text = re.sub(rf"\b({line.page}|{len(pages)})\b", "#", text)
        return round(line.top), text

    counts = Counter(pattern(line) for lines in pages for line in lines if line.at_edge)
    often = max(2, len(pages) * 0.6)
    return [
        line
        for lines in pages
        for line in lines
        if not (line.at_edge and counts[pattern(line)] >= often)
    ]


def _normal_size(lines: list[Line]) -> float:
    """Most letters belong to normal text, so the most common size is the normal one."""
    letters: Counter[float] = Counter()
    for line in lines:
        letters[round(line.size, 1)] += len(line.text)
    return letters.most_common(1)[0][0]


def _find_structure(lines: list[Line]) -> list[Section]:
    """Decide what is a heading, what belongs to one paragraph, and what is a table."""
    normal = _normal_size(lines)
    usual_space = _usual_space([line for line in lines if round(line.size, 1) == normal])

    def is_heading(line: Line) -> bool:
        return line.size >= normal * HEADING_SIZE and len(line.text) <= HEADING_LENGTH

    # The largest letters are the highest level. If only the first heading has them, it is
    # the title of the document.
    headings = [round(line.size, 1) for line in lines if is_heading(line)]
    sizes = sorted(set(headings), reverse=True)
    has_title = bool(headings) and headings[0] == sizes[0] and headings.count(sizes[0]) == 1
    first_level = 0 if has_title else 1

    outline = Outline()
    paragraph: list[Line] = []
    # The first rows of a table that may continue on the next page, and its page.
    header: tuple[tuple[str, ...], ...] = ()
    header_page = 0

    def finish_paragraph() -> None:
        if paragraph and is_heading(paragraph[0]):
            level = sizes.index(round(paragraph[0].size, 1)) + first_level
            outline.add_heading(level, " ".join(line.text for line in paragraph))
        elif paragraph:
            pages = (paragraph[0].page, paragraph[-1].page)
            outline.add_text(" ".join(line.text for line in paragraph), pages)
        paragraph.clear()

    for line in lines:
        if line.table:
            finish_paragraph()
            rows = line.table
            continues = header and line.page == header_page + 1 and len(header[0]) == len(rows[0])
            if continues and rows[: len(header)] != header:
                rows = (*header, *rows)
            header, header_page = rows[: count_header_rows(rows)], line.page
            for row in describe_table(rows):
                outline.add_text(row, (line.page,))
            continue
        header = ()
        new_page = bool(paragraph) and paragraph[-1].page != line.page
        if (new_page and is_heading(line)) or (
            paragraph and not _continues(paragraph[-1], line, usual_space)
        ):
            finish_paragraph()
        paragraph.append(line)
    finish_paragraph()
    return outline.sections


def _usual_space(lines: list[Line]) -> float:
    """Measure the space between two lines of the same paragraph."""
    spaces = sorted(
        after.top - before.bottom for before, after in pairwise(lines) if before.page == after.page
    )
    # The spaces between paragraphs are larger, so we look at the smaller ones.
    return spaces[(len(spaces) - 1) // 4] if spaces else 0


def _continues(before: Line, after: Line, usual_space: float) -> bool:
    """Decide if a line belongs to the same paragraph as the line before it."""
    if abs(before.size - after.size) > 0.5:
        return False
    if before.page != after.page:
        # A sentence that is not finished continues on the next page.
        return not before.text.rstrip().endswith((".", "!", "?", ":"))
    return after.top - before.bottom <= max(usual_space, 1) * PARAGRAPH_SPACE
