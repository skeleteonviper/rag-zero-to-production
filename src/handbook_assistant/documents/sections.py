"""The shapes that all readers and the splitter share."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import zip_longest

from handbook_assistant.errors import DocumentError
from handbook_assistant.visible import visible_text

# All text of one document, in letters. A thousand pages have about 3 million.
MOST_LETTERS = 10_000_000


@dataclass(frozen=True)
class Block:
    """A paragraph, a list item or a table row."""

    text: str
    pages: tuple[int, ...] = ()  # where it starts and ends. Only PDF files have fixed pages


@dataclass
class Section:
    """The text under one heading."""

    heading: str  # empty when the document has no headings
    blocks: list[Block] = field(default_factory=list)


@dataclass(frozen=True)
class Chunk:
    """One small piece of a document."""

    source: str  # where the text came from, so the answer can cite it
    text: str


class Outline:
    """Collects text under its headings, and remembers which heading is inside which."""

    def __init__(self) -> None:
        self._trail: list[tuple[int, str]] = []
        self.sections = [Section("")]
        self._letters = 0

    def add_heading(self, level: int, text: str) -> None:
        """Start a new section. Level 0 is the title of the document, 1 a chapter, and so on."""
        text = " ".join(visible_text(text).split())
        self._letters = _count(self._letters, text)
        # A heading without text is normally kept, because it can be a rule itself. But a title
        # only names the document, and a chapter is repeated in the headings inside it.
        if not self.sections[-1].blocks and (not self._trail or level > self._trail[-1][0]):
            self.sections.pop()
        # A new chapter closes the previous one, and the title is not part of the trail.
        self._trail = [(old, name) for old, name in self._trail if 0 < old < level]
        self._trail.append((level, text))
        self.sections.append(Section(" > ".join(name for _, name in self._trail)))

    def add_text(self, text: str, pages: tuple[int, ...] = ()) -> None:
        """Add a paragraph to the current section."""
        text = visible_text(text).strip()
        self._letters = _count(self._letters, text)
        if text:
            self.sections[-1].blocks.append(Block(text, pages))


def _count(letters: int, text: str) -> int:
    """Stop before a small file fills the memory. Repeating the names of columns makes it grow."""
    letters += len(text)
    if letters > MOST_LETTERS:
        raise DocumentError(
            f"It has too much text: more than {MOST_LETTERS // 1_000_000} million letters. "
            "Cut it into several documents."
        )
    return letters


def describe_table(rows: Sequence[Sequence[str]]) -> list[str]:
    """Write each row as a text that makes sense alone, like "City: Oslo; Limit: 190 euros".

    A row such as "Oslo 190" means nothing once it is separated from the first row.
    """
    cells: list[list[str]] = []
    letters = 0
    for row in rows:
        # A cell that goes over many rows is repeated in each of them.
        letters = _count(letters, "".join(row))
        cells.append([" ".join(cell.split()) for cell in row])
    first = count_header_rows(cells)
    titles, body = cells[: first - 1], cells[first:]
    if not body:
        return [" | ".join(cell for cell in row if cell) for row in cells]
    names = cells[first - 1]
    described = [row[0] for row in titles]
    letters = 0
    for row in body:
        pairs = zip_longest(names, row, fillvalue="")
        text = "; ".join(f"{name}: {cell}" if name else cell for name, cell in pairs if cell)
        letters = _count(letters, text)
        described.append(text)
    return described


def count_header_rows(rows: Sequence[Sequence[str]]) -> int:
    """Return 1, or more when titles over the whole table stand above the names of the columns."""

    def is_title(row: Sequence[str]) -> bool:
        return len(row) > 1 and bool(row[0]) and not any(row[1:])

    count = 1
    while count < len(rows) - 1 and is_title(rows[count - 1]):
        count += 1
    return count
