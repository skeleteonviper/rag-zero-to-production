"""Read PDF files.

A PDF only says which letter stands where on the page. It does not know what a heading or a
paragraph is, so we find that out from the size of the letters and the space between the lines.
"""

import logging
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from statistics import median

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException

from handbook_assistant.documents.sections import Outline, Section, describe_table
from handbook_assistant.errors import DocumentError

logger = logging.getLogger(__name__)
# The library also reports small mistakes in files that people cannot repair.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

HEADING_SIZE = 1.15  # letters at least this much larger than normal text
HEADING_LENGTH = 120  # longer lines are not headings
PARAGRAPH_SPACE = 1.5  # a space this much larger than usual starts a paragraph
PAGE_EDGE = 0.12  # the part at the top and bottom where page numbers and repeated titles stand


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
        with pdfplumber.open(path) as document:
            pages = [_read_page(page) for page in document.pages]
    except PdfminerException as error:
        if error.args and isinstance(error.args[0], PDFPasswordIncorrect):
            raise DocumentError("It is protected with a password.") from None
        raise DocumentError("It is damaged or not a real PDF file.") from None

    empty = [number for number, lines in enumerate(pages, 1) if not lines]
    if len(empty) == len(pages):
        raise DocumentError(
            "It has no text that a computer can read. It is probably a scan, so a photo of each "
            "page. Use the original file, or a program that recognises text (OCR)."
        )
    if empty:
        # It may only be a picture on the cover, but it may also be a scanned contract.
        logger.warning(
            "%s: found no text on page %s. If there is something to read, search cannot find it.",
            path.name,
            ", ".join(map(str, empty)),
        )
    return _find_structure(_without_repeated_lines(pages))


def _read_page(page: Page) -> list[Line]:
    """Return the lines and tables of a page, from top to bottom."""
    tables = page.find_tables()
    found = [
        Line(
            page.page_number,
            table.bbox[1],
            table.bbox[3],
            "",
            table=tuple(tuple(cell or "" for cell in row) for row in table.extract()),
        )
        for table in tables
    ]

    for line in page.extract_text_lines():
        middle = (line["top"] + line["bottom"]) / 2
        if any(table.bbox[1] <= middle <= table.bbox[3] for table in tables):
            continue  # this text is already in the table
        text = line["text"].replace("\x00", "")  # the database refuses this invisible sign
        # Letters without a known meaning look like "(cid:12)". Such text is useless.
        if text.count("(cid:") > len(text.split()) / 2:
            raise DocumentError(
                "Its letters cannot be read, because the file does not say what they mean. "
                "Create the PDF again from the original file."
            )
        edge = middle < page.height * PAGE_EDGE or middle > page.height * (1 - PAGE_EDGE)
        size = median(char["size"] for char in line["chars"])
        found.append(Line(page.page_number, line["top"], line["bottom"], text, size, edge))

    page.close()  # frees memory, which matters for long documents
    return sorted(found, key=lambda line: line.top)


def _without_repeated_lines(pages: list[list[Line]]) -> list[Line]:
    """Leave out page numbers and titles that are repeated on most pages."""

    def pattern(line: Line) -> tuple[int, str]:
        return round(line.top), re.sub(r"\d+", "#", line.text)  # "Page 2 of 4" is "Page # of #"

    counts = Counter(pattern(line) for lines in pages for line in lines if line.at_edge)
    often = max(2, len(pages) * 0.6)
    return [
        line
        for lines in pages
        for line in lines
        if not (line.at_edge and counts[pattern(line)] >= often)
    ]


def _find_structure(lines: list[Line]) -> list[Section]:
    """Decide what is a heading, what belongs to one paragraph, and what is a table."""
    # Most letters belong to normal text, so the most common size is the normal one.
    letters: Counter[float] = Counter()
    for line in lines:
        letters[round(line.size, 1)] += len(line.text)
    normal = letters.most_common(1)[0][0]
    usual_space = _usual_space([line for line in lines if round(line.size, 1) == normal])

    def is_heading(line: Line) -> bool:
        return line.size >= normal * HEADING_SIZE and len(line.text) <= HEADING_LENGTH

    # The largest letters are the highest level. If only the first heading has them, it is
    # the title of the document.
    headings = [round(line.size, 1) for line in lines if is_heading(line)]
    sizes = sorted(set(headings), reverse=True)
    first_level = 0 if headings and headings.count(sizes[0]) == 1 else 1

    outline = Outline()
    paragraph: list[Line] = []
    header: tuple[str, ...] = ()  # the first row of a table that may continue on the next page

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
            if header and len(header) == len(rows[0]) and rows[0] != header:
                rows = (header, *rows)
            header = rows[0]
            for row in describe_table(rows):
                outline.add_text(row, (line.page,))
            continue
        header = ()
        if paragraph and not _continues(paragraph[-1], line, usual_space):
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
