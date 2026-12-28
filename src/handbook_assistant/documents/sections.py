"""The shapes that all readers and the splitter share."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import zip_longest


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

    def add_heading(self, level: int, text: str) -> None:
        """Start a new section. Level 0 is the title of the document, 1 a chapter, and so on."""
        text = " ".join(_clean(text).split())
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
        text = _clean(text).strip()
        if text:
            self.sections[-1].blocks.append(Block(text, pages))


def _clean(text: str) -> str:
    """Remove an invisible sign that some files contain and the database refuses."""
    return text.replace("\x00", "")


def describe_table(rows: Sequence[Sequence[str]]) -> list[str]:
    """Write each row as a text that makes sense alone, like "City: Oslo; Limit: 190 euros".

    A row such as "Oslo 190" means nothing once it is separated from the first row.
    """
    cells = [[" ".join(cell.split()) for cell in row] for row in rows]
    first = count_header_rows(cells)
    titles, body = cells[: first - 1], cells[first:]
    if not body:
        return [" | ".join(cell for cell in row if cell) for row in cells]
    names = cells[first - 1]
    return [row[0] for row in titles] + [
        "; ".join(
            f"{name}: {cell}" if name else cell
            for name, cell in zip_longest(names, row, fillvalue="")
            if cell
        )
        for row in body
    ]


def count_header_rows(rows: Sequence[Sequence[str]]) -> int:
    """Return 1, or more when titles over the whole table stand above the names of the columns."""

    def is_title(row: Sequence[str]) -> bool:
        return len(row) > 1 and bool(row[0]) and not any(row[1:])

    count = 1
    while count < len(rows) - 1 and is_title(rows[count - 1]):
        count += 1
    return count
