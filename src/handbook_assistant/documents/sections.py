"""The shapes that all readers and the splitter share."""

from collections.abc import Sequence
from dataclasses import dataclass, field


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
        # A new chapter closes the previous one, and the title is not part of the trail.
        self._trail = [(old, name) for old, name in self._trail if 0 < old < level]
        self._trail.append((level, text))
        self.sections.append(Section(" > ".join(name for _, name in self._trail)))

    def add_text(self, text: str, pages: tuple[int, ...] = ()) -> None:
        """Add a paragraph to the current section."""
        if text.strip():
            self.sections[-1].blocks.append(Block(text.strip(), pages))


def describe_table(rows: Sequence[Sequence[str]]) -> list[str]:
    """Write each row as a text that makes sense alone, like "City: Oslo; Limit: 190 euros".

    A row such as "Oslo 190" means nothing once it is separated from the first row.
    """
    header, *body = [[" ".join(cell.split()) for cell in row] for row in rows]
    if not body or not all(header):
        return [" | ".join(cell for cell in row if cell) for row in (header, *body)]
    return [
        "; ".join(f"{name}: {cell}" for name, cell in zip(header, row, strict=False) if cell)
        for row in body
    ]
