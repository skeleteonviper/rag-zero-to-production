"""Measuring quality: a wrong measurement is worse than none, so we test it well."""

from pathlib import Path

import pytest

from handbook_assistant.answer_check import Answer, Outcome, Source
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
    names_right_source,
    save_score,
)
from handbook_assistant.prompt import NOT_FOUND
from support import read_folder

PROJECT = Path(__file__).parents[1]
VALID = 'id = "a"\nkind = "same_words"\nquestion = "Q?"\nsource = "a.md > A"\nfacts = ["1"]\n'


def ask_about(*facts: str) -> Question:
    return Question(id="a", kind="same_words", question="Q?", source="a.md > A", facts=facts)


def answered(text: str, *sources: str) -> Answer:
    pieces = [Source(number, Chunk(source, "")) for number, source in enumerate(sources, 1)]
    return Answer(text, Outcome.ANSWERED, pieces)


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
        (["3"], "After a few days [3].", False),  # a source number is not a fact
        (["no|not covered"], "The sources do not say if beer is paid.", False),
        (["no|not covered"], "No, beer is not paid [1].", True),
        (["can't book"], "You can\u2019t book it [1].", True),  # another kind of apostrophe
        (["1.5"], "It is 125.", False),  # the dot is a dot, not "any character"
    ],
)
def test_answers_with_facts(facts: list[str], answer: str, correct: bool) -> None:
    assert is_correct(ask_about(*facts), answered(answer)) is correct


def test_admitting_not_knowing_is_right_only_when_there_is_no_answer() -> None:
    question = Question(id="a", kind="no_answer", question="Q?")
    not_found = Answer(NOT_FOUND, Outcome.NOT_FOUND)
    assert is_correct(question, not_found)
    assert not is_correct(question, answered("You get 24 days."))
    assert not is_correct(ask_about("could"), not_found)
    # "I am not sure" is neither an answer nor an honest "it is not there".
    not_sure = Answer("24", Outcome.UNCONFIRMED)
    assert not is_correct(question, not_sure)
    assert not is_correct(ask_about("24"), not_sure)


def test_an_answer_must_name_the_piece_that_holds_it() -> None:
    question = ask_about("24")
    assert names_right_source(question, answered("24", "b.md > B", "a.md > A"))
    assert not names_right_source(question, answered("24", "b.md > B"))
    # The closest pieces under "I could not find that" do not count.
    closest = [Source(1, Chunk("a.md > A", ""))]
    assert not names_right_source(question, Answer(NOT_FOUND, Outcome.NOT_FOUND, closest))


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


@pytest.mark.parametrize(
    ("answer", "correct"),
    [
        ("You cannot book business class [1].", True),
        ("Business class is not possible [1].", True),
        ("You cannot change the ticket [1]. Book business class in the portal [2].", False),
        ("The sources cannot tell how to book business class [1].", False),
    ],
)
def test_question_with_a_wrong_belief(answer: str, correct: bool) -> None:
    chunks = read_folder(PROJECT / "data" / "handbook")
    questions = load_questions(PROJECT / "data" / "evaluation" / "questions.toml", chunks)
    (question,) = (question for question in questions if question.id == "business-class")
    assert is_correct(question, answered(answer)) is correct


@pytest.mark.parametrize("name", ["questions.toml", "follow_ups.toml"])
def test_real_questions_fit_the_real_handbook(name: str) -> None:
    chunks = read_folder(PROJECT / "data" / "handbook")
    assert load_questions(PROJECT / "data" / "evaluation" / name, chunks)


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
