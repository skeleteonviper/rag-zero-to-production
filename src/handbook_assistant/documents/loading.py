"""Read every document in a folder, with the right reader for each kind of file."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from handbook_assistant.access import RULES_FILE
from handbook_assistant.documents.markdown import read_markdown
from handbook_assistant.documents.pdf import read_pdf
from handbook_assistant.documents.plain_text import read_plain_text
from handbook_assistant.documents.sections import Chunk, Section
from handbook_assistant.documents.splitting import split_section
from handbook_assistant.documents.word import read_word
from handbook_assistant.errors import DocumentError, UnreadableFileError

logger = logging.getLogger(__name__)

# About 2,000 pages. One worker prepares the documents of everybody, so none may keep it for days.
MOST_PIECES = 5_000

# To support another kind of file, write a reader and add it here.
READERS: dict[str, Callable[[Path], list[Section]]] = {
    ".md": read_markdown,
    ".txt": read_plain_text,
    ".pdf": read_pdf,
    ".docx": read_word,
}


def find_documents(folder: Path) -> dict[str, Path]:
    """Find all documents we can read, also in folders inside it. Returns names and files."""

    def stop(error: OSError) -> NoReturn:
        # Never skip a folder in silence: its documents would look as if they were deleted.
        place = Path(error.filename or folder).absolute()
        raise DocumentError(f"This folder does not exist or cannot be opened: {place}") from None

    try:
        paths = [place / name for place, _, names in folder.walk(on_error=stop) for name in names]
    except OSError as error:  # for example a network drive that disappears in the middle
        stop(error)
    files = {}
    for path in sorted(paths):
        # Skip hidden files, and the "~$" files that Word makes while a document is open.
        if path.name.startswith((".", "~$")):
            continue
        name = path.relative_to(folder).as_posix()
        if name == RULES_FILE:
            continue  # it says who may read the documents, and is not one itself
        if path.is_dir():
            logger.warning("%s: skipped, because we do not follow links to folders.", name)
        elif path.suffix.lower() in READERS:
            files[name] = path
        else:
            logger.warning("%s: skipped, because we cannot read this kind of file.", name)

    if not files:
        raise DocumentError(f"No documents ({', '.join(READERS)}) in: {folder.absolute()}")
    return files


def read_document(path: Path, name: str, limit: int) -> list[Chunk]:
    """Read one document and cut it into pieces. No piece is longer than the limit."""
    try:
        sections = READERS[path.suffix.lower()](path)
    except OSError:
        raise UnreadableFileError("The file cannot be opened.") from None
    chunks = [chunk for section in sections for chunk in split_section(name, section, limit)]
    if not chunks:
        logger.warning("%s: this document has no text.", name)
    if len(chunks) > MOST_PIECES:
        raise DocumentError(
            f"It is too long: {len(chunks)} pieces, and the limit is {MOST_PIECES}. "
            "Cut it into several documents."
        )
    return chunks
