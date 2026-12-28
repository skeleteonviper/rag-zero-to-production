"""Read every document in a folder, with the right reader for each kind of file."""

import logging
from collections.abc import Callable
from pathlib import Path

from handbook_assistant.documents.markdown import read_markdown
from handbook_assistant.documents.pdf import read_pdf
from handbook_assistant.documents.plain_text import read_plain_text
from handbook_assistant.documents.sections import Chunk, Section
from handbook_assistant.documents.splitting import split_section
from handbook_assistant.documents.word import read_word
from handbook_assistant.errors import DocumentError

logger = logging.getLogger(__name__)

# To support another kind of file, write a reader and add it here.
READERS: dict[str, Callable[[Path], list[Section]]] = {
    ".md": read_markdown,
    ".txt": read_plain_text,
    ".pdf": read_pdf,
    ".docx": read_word,
}


def load_chunks(folder: Path, limit: int) -> list[Chunk]:
    """Read all documents, also in folders inside it. No piece is longer than the limit."""
    if not folder.is_dir():
        raise DocumentError(f"The handbook folder does not exist: {folder.absolute()}")

    chunks = []
    for path in sorted(folder.rglob("*")):
        # Skip hidden files, and the "~$" files that Word makes while a document is open.
        if not path.is_file() or path.name.startswith((".", "~$")):
            continue
        name = path.relative_to(folder).as_posix()
        reader = READERS.get(path.suffix.lower())
        if not reader:
            logger.warning("%s: skipped, because we cannot read this kind of file.", name)
            continue
        chunks += _read(path, name, reader, limit)

    if not chunks:
        raise DocumentError(
            f"No documents with text ({', '.join(READERS)}) in: {folder.absolute()}"
        )
    return chunks


def _read(
    path: Path, name: str, reader: Callable[[Path], list[Section]], limit: int
) -> list[Chunk]:
    """Read one document and cut it into pieces."""
    try:
        sections = reader(path)
    except (DocumentError, OSError) as error:
        # Stop instead of skipping: a missing document would give wrong answers unnoticed.
        reason = error if isinstance(error, DocumentError) else "The file cannot be opened."
        raise DocumentError(f"Could not read {name}. {reason}") from error

    chunks = [chunk for section in sections for chunk in split_section(name, section, limit)]
    if not chunks:
        logger.warning("%s: this document has no text.", name)
    return chunks
