"""Measure quality: ask questions with known answers and count what goes right.

Search and answers are measured separately. When an answer is wrong, this tells us where to
look: did we give the model the wrong pieces, or did it use the right ones badly?
"""

import json
import re
import tomllib
from collections.abc import Collection
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from handbook_assistant.answer_check import Answer, Outcome, remove_citations
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import EvaluationError
from handbook_assistant.follow_up import Exchange
from handbook_assistant.search import Match

Kind = Literal["same_words", "other_words", "exact", "follow_up", "new_topic", "no_answer"]

# For each question id: the place of the right piece in the results (1 is best), or None.
Positions = dict[str, int | None]


class Question(BaseModel):
    """One question and what we know about its answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)  # refuse misspelled field names

    id: str = Field(min_length=1)
    kind: Kind
    question: str = Field(min_length=1)
    source: str | None = None
    passage: str = ""
    facts: tuple[str, ...] = ()
    earlier: tuple[Exchange, ...] = ()  # the conversation before a follow-up question

    @model_validator(mode="after")
    def answer_fits_kind(self) -> Self:
        """A question needs a source and facts, unless the handbook has no answer."""
        has_answer = self.kind != "no_answer"
        if bool(self.source) != has_answer or bool(self.facts) != has_answer:
            raise ValueError("needs a source and facts, or neither when kind is no_answer")
        if self.passage and not has_answer:
            raise ValueError("cannot have a passage when kind is no_answer")
        return self


class QuestionSet(BaseModel):
    """The content of a file with questions."""

    model_config = ConfigDict(extra="forbid")
    questions: list[Question] = Field(min_length=1)


class SavedScore(BaseModel):
    """The search score that new changes are compared with."""

    model_config = ConfigDict(extra="forbid")
    search_limit: int
    embedding_model: str  # the models that made this score. Others may be compared with it
    reranker: str  # its name, or "none"
    positions: Positions


def load_questions(path: Path, chunks: Collection[Chunk]) -> list[Question]:
    """Read the questions and refuse any that could give a false score."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        questions = QuestionSet.model_validate(data).questions
    except (OSError, ValueError) as error:  # ValueError covers wrong TOML and wrong fields
        raise EvaluationError(f"Could not use {path}:\n{explain(error)}") from None

    ids = [question.id for question in questions]
    repeated = sorted({name for name in ids if ids.count(name) > 1})
    if repeated:
        raise EvaluationError(f"These question ids are used twice: {', '.join(repeated)}")

    # A renamed handbook section would otherwise look like a search failure.
    for question in questions:
        if question.source and not any(holds_answer(question, chunk) for chunk in chunks):
            passage = f' with the words "{question.passage}"' if question.passage else ""
            raise EvaluationError(
                f'Question "{question.id}" expects "{question.source}"{passage}, '
                "but the handbook has no such piece."
            )
    return questions


def holds_answer(question: Question, chunk: Chunk) -> bool:
    """Decide if this is the right piece for a question."""
    # Pages may change with every new version of a PDF, so they do not count.
    section = re.sub(r", pages? [\d-]+$", "", chunk.source)
    words = " ".join(chunk.text.split())
    return section == question.source and question.passage in words


def find_position(question: Question, matches: list[Match]) -> int | None:
    """Return the place of the right piece in the search results, or None."""
    for position, match in enumerate(matches, 1):
        if holds_answer(question, match.chunk):
            return position
    return None


def is_correct(question: Question, answer: Answer) -> bool:
    """Decide if an answer is right.

    This is a simple check that always gives the same result, but it only looks for the
    expected facts. It cannot notice a wrong sentence next to a right one.
    """
    if question.kind == "no_answer":
        return answer.outcome is Outcome.NOT_FOUND
    return answer.outcome is Outcome.ANSWERED and all(
        contains_fact(answer.text, fact) for fact in question.facts
    )


def names_right_source(question: Question, answer: Answer) -> bool:
    """Decide if an answer sends the person to the piece where they can read it.

    It may name other pieces too. An answer that names everything always counts as right here.
    """
    return answer.outcome is Outcome.ANSWERED and any(
        holds_answer(question, source.chunk) for source in answer.sources
    )


def contains_fact(answer: str, fact: str) -> bool:
    """Look for one of the accepted spellings as whole words, so "5" is not found in "45"."""
    answer = remove_citations(answer).replace("\u2019", "'")  # the curly apostrophe
    spellings = "|".join(re.escape(spelling) for spelling in fact.split("|"))
    return re.search(rf"(?<!\w)(?:{spellings})(?!\w)", answer, re.IGNORECASE) is not None


def save_score(path: Path, score: SavedScore) -> None:
    """Write the score to a file that is stored with the code."""
    path.write_text(score.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def compare_with_saved(path: Path, now: SavedScore) -> list[str]:
    """Return the reasons why search is worse than the saved score. Empty means it is not."""
    try:
        saved = SavedScore.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        raise EvaluationError(
            f"Could not use {path}. Create it with --save.\n{explain(error)}"
        ) from None

    # Only a comparison with the same questions and the same limit is fair.
    if saved.search_limit != now.search_limit or saved.positions.keys() != now.positions.keys():
        raise EvaluationError(
            "The questions or SEARCH_LIMIT changed, so the scores cannot be compared. "
            "Look at the new score, then use --save."
        )

    problems = []
    for name, count in (("found", count_found), ("first", count_first)):
        before, after = count(saved.positions.values()), count(now.positions.values())
        if after < before:
            problems.append(f"right piece {name}: {after}, was {before}")
    if problems:
        for name, place in now.positions.items():
            old = saved.positions[name]
            if old is not None and (place is None or place > old):
                problems.append(f"{name}: place {place or 'not found'}, was {old}")
    return problems


def count_found(positions: Collection[int | None]) -> int:
    """How often the right piece was among the results."""
    return sum(position is not None for position in positions)


def count_first(positions: Collection[int | None]) -> int:
    """How often the right piece was the best result."""
    return sum(position == 1 for position in positions)


def explain(error: Exception) -> str:
    """Describe the problem in a few short lines."""
    if isinstance(error, ValidationError):
        return "\n".join(
            f"  - {'.'.join(str(part) for part in problem['loc'])}: "
            f"{problem['msg'].removeprefix('Value error, ')}"
            for problem in error.errors()
        )
    return f"  - {error}"
