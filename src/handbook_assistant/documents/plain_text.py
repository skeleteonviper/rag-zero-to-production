"""Read plain text files. They have no headings, so the whole text is one section."""

from pathlib import Path

from handbook_assistant.documents.sections import Block, Section
from handbook_assistant.errors import DocumentError


def read_plain_text(path: Path) -> list[Section]:
    """Return one section with all paragraphs. An empty line ends a paragraph."""
    parts = read_utf8(path).split("\n\n")
    return [Section("", [Block(part.strip()) for part in parts if part.strip()])]


def read_utf8(path: Path) -> str:
    """Read a text file, and refuse one with damaged letters."""
    try:
        # "utf-8-sig" also accepts files saved by Windows programs that add a hidden mark.
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise DocumentError("It is not saved as UTF-8.") from None
