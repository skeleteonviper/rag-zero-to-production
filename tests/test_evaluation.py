"""Measuring quality: a wrong measurement is worse than none, so we test it well."""

from pathlib import Path

import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.errors import EvaluationError
from handbook_assistant.evaluation import (
    Positions,
    Question,
    SavedScore,
    compare_with_saved,
    holds_answer,
    is_correct,
    load_questions,
    save_score,
)
from handbook_assistant.prompt import NOT_FOUND
from support import read_folder

PROJECT = Path(__file__).parents[1]
VALID = 'id = "a"\nkind = "same_words"\nquestion = "Q?"\nsource = "a.md > A"\nfacts = ["1"]\n'


def ask_about(*facts: str) -> Question:
    return Question(id="a", kind="same_words", question="Q?", source="a.md > A", facts=facts)


def score(positions: Positions, limit: int = 3) -> SavedScore:
    return SavedScore(
        search_limit=limit, embedding_model="small", reranker="none", positions=positions
    )


@pytest.mark.parametrize(
    ("facts", "answer", "correct"),
    [
        (["24"], "You get 24 days [1].", True),
        (["5"], "You get 45 days.", False),  # part of another number does not count
        (["31 March|March 31"], "They expire on march 31.", True),
        (["24", "31 March"], "You get 24 days.", False),  # every fact is needed
        (["24"], f"24? {NOT_FOUND}", False),
        (["3"], "After a few days [3].", False),  # a source number is not a fact
        (["no|not covered"], "The sources do not say if beer is paid.", False),
        (["no|not covered"], "No, beer is not paid [1].", True),
        (["1.5"], "It is 125.", False),  # the dot is a dot, not "any character"
    ],
)
def test_answers_with_facts(facts: list[str], answer: str, correct: bool) -> None:
    assert is_correct(ask_about(*facts), answer) is correct


def test_admitting_not_knowing_is_right_only_when_there_is_no_answer() -> None:
    question = Question(id="a", kind="no_answer", question="Q?")
    assert is_correct(question, NOT_FOUND)
    assert not is_correct(question, "You get 24 days.")


@pytest.mark.parametrize(
    ("source", "text", "right"),
    [
        ("a.pdf > A, page 3", "It costs\n5 euros.", True),  # pages and line breaks do not count
        ("a.pdf > A, pages 3-4", "It costs 5 euros.", True),
        ("a.pdf > A", "Another part of the same section.", False),
        ("a.pdf > B", "It costs 5 euros.", False),
    ],
)
def test_right_piece_of_a_long_section(source: str, text: str, right: bool) -> None:
    question = ask_about("5").model_copy(update={"source": "a.pdf > A", "passage": "costs 5 euros"})
    assert holds_answer(question, Chunk(source, text)) is right


def test_real_questions_fit_the_real_handbook() -> None:
    chunks = read_folder(PROJECT / "data" / "handbook")
    assert load_questions(PROJECT / "data" / "evaluation" / "questions.toml", chunks)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("not toml", "Could not use"),
        ("questions = []", "questions"),
        ("[[questions]]\n" + VALID + 'sorce = "typo"', "sorce"),
        ("[[questions]]\n" + VALID.replace('facts = ["1"]\n', ""), "needs a source and facts"),
        ("[[questions]]\n" + VALID.replace("same_words", "no_answer"), "or neither"),
        (f"[[questions]]\n{VALID}\n[[questions]]\n{VALID}", "used twice: a"),
        ("[[questions]]\n" + VALID.replace("> A", "> B"), "no such piece"),
        ("[[questions]]\n" + VALID + 'passage = "other words"', 'with the words "other words"'),
    ],
)
def test_bad_question_files_are_refused(tmp_path: Path, text: str, message: str) -> None:
    path = tmp_path / "questions.toml"
    path.write_text(text)
    with pytest.raises(EvaluationError, match=message):
        load_questions(path, [Chunk("a.md > A", "A\nSome text")])


@pytest.mark.parametrize(
    ("before", "after", "worse"),
    [
        ({"a": 1, "b": None}, {"a": 1, "b": None}, False),
        ({"a": 2, "b": None}, {"a": 1, "b": 3}, False),
        ({"a": 1, "b": None}, {"a": None, "b": None}, True),  # no longer found
        ({"a": 1, "b": None}, {"a": 2, "b": None}, True),  # found, but no longer first
    ],
)
def test_comparing_scores(tmp_path: Path, before: Positions, after: Positions, worse: bool) -> None:
    path = tmp_path / "score.json"
    save_score(path, score(before))
    problems = compare_with_saved(path, score(after))
    assert bool(problems) is worse
    assert any(problem.startswith("a: place") for problem in problems) is worse


def test_unfair_comparisons_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "score.json"
    with pytest.raises(EvaluationError, match="--save"):
        compare_with_saved(path, score({"a": 1}))

    save_score(path, score({"a": 1}))
    for different in (score({"a": 1}, limit=5), score({"b": 1})):
        with pytest.raises(EvaluationError, match="cannot be compared"):
            compare_with_saved(path, different)
