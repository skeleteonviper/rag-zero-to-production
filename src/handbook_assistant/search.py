"""Step 2, retrieve: find the pieces that match the question.

This is still the simple word search from lesson 1. Lesson 3 measures how good it is, and
lesson 4 replaces it.
"""

import math
import re
from dataclasses import dataclass

from handbook_assistant.documents import Chunk

# Words that appear everywhere and say nothing about the topic.
STOP_WORDS = frozenset(
    "a an and any are as at be by can do does for from get have how i if in is it "
    "many may me much must my need of on or our the there to up we what when who "
    "will with you your".split()
)


@dataclass(frozen=True)
class Match:
    """A piece that fits the question, and why."""

    chunk: Chunk
    score: float
    shared_words: tuple[str, ...]


def meaningful_words(text: str) -> set[str]:
    """Return the words that matter, in lower case, without repeats."""
    # \w also covers letters such as "é", so names and other languages work.
    return set(re.findall(r"\w+", text.lower())) - STOP_WORDS


def search(question: str, chunks: list[Chunk], limit: int) -> list[Match]:
    """Return the best matching pieces, best first."""
    question_words = meaningful_words(question)
    chunk_words = [meaningful_words(chunk.text) for chunk in chunks]

    # A word used in few pieces is a stronger clue than a common one, so it earns more points.
    points = {}
    for word in question_words:
        used_in = sum(word in words for words in chunk_words)
        if used_in:
            points[word] = math.log(1 + len(chunks) / used_in)

    matches = []
    for chunk, words in zip(chunks, chunk_words, strict=True):
        shared = tuple(sorted(points.keys() & words))
        # Keep only pieces that share at least one word with the question.
        if shared:
            matches.append(Match(chunk, sum(points[word] for word in shared), shared))
    return sorted(matches, key=lambda match: match.score, reverse=True)[:limit]
