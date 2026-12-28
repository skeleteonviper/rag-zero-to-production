"""Read Markdown files, where "# " starts the title and "## " starts a section."""

from pathlib import Path

from handbook_assistant.documents.plain_text import read_utf8
from handbook_assistant.documents.sections import Block, Section


def read_markdown(path: Path) -> list[Section]:
    """Return one section per "## " heading."""
    introduction, *parts = f"\n{read_utf8(path)}".split("\n## ")

    # Keep text that stands before the first section, so that nothing is lost silently.
    # A line that starts with "# " is only the title of the page.
    lines = introduction.strip().splitlines()
    title = lines.pop(0)[2:].strip() if lines and lines[0].startswith("# ") else ""
    sections = [Section(title, _paragraphs("\n".join(lines)))]

    for part in parts:
        heading, _, body = part.partition("\n")
        sections.append(Section(heading.strip(), _paragraphs(body)))
    return sections


def _paragraphs(text: str) -> list[Block]:
    """An empty line ends a paragraph."""
    return [Block(part.strip()) for part in text.split("\n\n") if part.strip()]
