"""Read plain text files. They have no headings, so the whole text is one section."""

import re
from io import TextIOWrapper
from pathlib import Path

from handbook_assistant.documents.opening import open_document
from handbook_assistant.documents.sections import Outline, Section
from handbook_assistant.errors import DocumentError


def read_plain_text(path: Path) -> list[Section]:
    """Return one section with all paragraphs. An empty line ends a paragraph."""
    outline = Outline()
    for paragraph in re.split(r"\n\s*\n", read_utf8(path)):
        outline.add_text(paragraph)
    return outline.sections


def read_utf8(path: Path) -> str:
    """Read a text file, and refuse one with damaged letters."""
    try:
        # "utf-8-sig" also accepts files saved by Windows programs that add a hidden mark.
        with TextIOWrapper(open_document(path), encoding="utf-8-sig") as file:
            return file.read()
    except UnicodeDecodeError:
        raise DocumentError("It is not saved as UTF-8.") from None
