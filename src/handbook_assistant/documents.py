"""Step 1, split: read the company documents and cut them into small pieces."""

from dataclasses import dataclass
from pathlib import Path

from handbook_assistant.errors import DocumentError

# Embedding models read only the first part of a long text, and some do not tell us. The rest
# could then never be found. This limit is safely below what our default model reads.
MAX_CHUNK_CHARACTERS = 4000


@dataclass(frozen=True)
class Chunk:
    """One small piece of a document."""

    source: str  # where the text came from, so the answer can cite it
    text: str


def split_document(name: str, text: str) -> list[Chunk]:
    """Cut one document into pieces, one per "## " section."""
    introduction, *sections = f"\n{text}".split("\n## ")
    chunks = []

    # Keep text that stands before the first section, so that nothing is lost silently.
    # A line that starts with "# " is only the title of the page.
    lines = introduction.strip().splitlines()
    title = lines.pop(0)[2:].strip() if lines and lines[0].startswith("# ") else ""
    body = "\n".join(lines).strip()
    if body:
        chunks.append(Chunk(f"{name} > {title or 'Introduction'}", f"{title}\n{body}".strip()))

    for section in sections:
        heading = section.partition("\n")[0].strip()
        chunks.append(Chunk(f"{name} > {heading}", section.strip()))
    return chunks


def load_chunks(folder: Path) -> list[Chunk]:
    """Read every Markdown document in a folder and return all the pieces."""
    if not folder.is_dir():
        raise DocumentError(f"The handbook folder does not exist: {folder.absolute()}")

    chunks = []
    for path in sorted(folder.glob("*.md")):
        try:
            # "utf-8-sig" also accepts files saved by Windows programs that add a hidden mark.
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            # Stop instead of skipping: a missing document would give wrong answers unnoticed.
            raise DocumentError(f"Could not read {path.name}. Is it saved as UTF-8?") from error
        chunks.extend(split_document(path.name, text))

    if not chunks:
        raise DocumentError(f"No Markdown (.md) documents with text in: {folder.absolute()}")
    for chunk in chunks:
        if len(chunk.text) > MAX_CHUNK_CHARACTERS:
            raise DocumentError(
                f'"{chunk.source}" is too long ({len(chunk.text)} characters, and the limit is '
                f'{MAX_CHUNK_CHARACTERS}). Divide it with more "## " headings.'
            )
    return chunks
