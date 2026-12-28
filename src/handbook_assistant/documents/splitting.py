"""Cut long sections into pieces that an embedding model can read completely.

We cut between paragraphs. Only a paragraph that is too long itself is cut between sentences,
and only a sentence that is too long is cut between words.
"""

import re
import textwrap
from dataclasses import dataclass

from handbook_assistant.documents.sections import Block, Chunk, Section

# The last sentence of a piece is repeated in the next one, unless it is longer than this. It
# often explains what the next sentences are about.
OVERLAP_CHARACTERS = 200


@dataclass(frozen=True)
class Part:
    """A paragraph, or a sentence of a long paragraph."""

    text: str
    pages: tuple[int, ...]
    new_line: bool  # False when it continues the paragraph before it


def split_section(name: str, section: Section, limit: int) -> list[Chunk]:
    """Return the pieces of one section. Each one has the heading, so that it makes sense alone."""
    where = f"{name} > {section.heading}" if section.heading else name
    blocks = section.blocks
    heading = section.heading
    if len(heading) > limit // 4:
        # Such a long "heading" is probably normal text. It must not fill every piece, so we
        # repeat only its beginning, and keep all of it once as text.
        heading = textwrap.shorten(heading, limit // 4, placeholder=" ...")
        where = f"{name} > {heading}"
        blocks = [Block(section.heading), *blocks]
    if heading and not blocks:
        return [Chunk(where, heading)]  # a heading can be a rule itself: "No dogs in the office"
    room = limit - len(heading) - 1

    pieces: list[list[Part]] = []
    for part in _parts(blocks, room):
        if pieces and _length([*pieces[-1], part]) <= room:
            pieces[-1].append(part)
            continue
        repeated = _last_sentence(pieces[-1]) if pieces else []
        fits = _length([*repeated, part]) <= room
        pieces.append([*repeated, part] if fits else [part])

    return [
        Chunk(
            source=where + _pages(piece),
            text=f"{heading}\n{_join(piece)}".strip(),
        )
        for piece in pieces
    ]


def _parts(blocks: list[Block], room: int) -> list[Part]:
    """Return the paragraphs, and cut those that are too long for one piece."""
    parts = []
    for block in blocks:
        sentences = [block.text] if len(block.text) <= room else _sentences(block.text)
        texts = [text for sentence in sentences for text in textwrap.wrap(sentence, room)]
        if len(texts) == 1:
            texts = [block.text]  # keep the line breaks of a paragraph that fits
        parts += [Part(text, block.pages, new_line=i == 0) for i, text in enumerate(texts)]
    return parts


def _sentences(text: str) -> list[str]:
    """Cut after a full stop, a question mark or an exclamation mark, also in other scripts."""
    return [part for part in re.split(r"(?<=[.!?])\s+|(?<=[。！？])", text) if part]  # noqa: RUF001


def _last_sentence(piece: list[Part]) -> list[Part]:
    """Return the end of a piece, to repeat it in the next one."""
    last = piece[-1]
    sentence = _sentences(last.text)[-1]
    if len(sentence) > OVERLAP_CHARACTERS:
        return []
    return [Part(sentence, last.pages, new_line=True)]


def _pages(piece: list[Part]) -> str:
    """Say on which pages a person finds this piece."""
    pages = [page for part in piece for page in part.pages]
    if not pages:
        return ""
    first, last = min(pages), max(pages)
    return f", page {first}" if first == last else f", pages {first}-{last}"


def _join(piece: list[Part]) -> str:
    """Put the parts together again."""
    return "".join(("\n" if part.new_line else " ") + part.text for part in piece).strip()


def _length(piece: list[Part]) -> int:
    return len(_join(piece))
