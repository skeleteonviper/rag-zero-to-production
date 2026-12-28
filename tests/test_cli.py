"""The "handbook" command, as a person uses it."""

import shutil
from pathlib import Path

import pytest

from handbook_assistant import cli
from handbook_assistant.errors import ModelError
from support import TEST_HANDBOOK, TEST_QUESTIONS


class FakeModel:
    """Gives a fixed answer, or fails like a real service would."""

    def __init__(self, answer: str | ModelError) -> None:
        self._answer = answer

    def reply(self, prompt: str) -> str:
        if isinstance(self._answer, ModelError):
            raise self._answer
        return self._answer


@pytest.fixture(autouse=True)
def test_handbook(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HANDBOOK_FOLDER", str(TEST_HANDBOOK))


def use_model(monkeypatch: pytest.MonkeyPatch, answer: str | ModelError) -> None:
    monkeypatch.setattr(cli, "create_model", lambda settings, client: FakeModel(answer))


def test_ask_prints_answer_and_sources(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "On Fridays [1]")
    assert cli.main(["ask", "When may dogs come?"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("On Fridays [1]")
    assert "[1] holidays.md > Pets" in output
    assert "STEP" not in output


def test_explain_shows_all_steps(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "On Fridays [1]")
    assert cli.main(["ask", "When may dogs come?", "--explain"]) == 0
    output = capsys.readouterr().out
    for step in ("SPLIT", "RETRIEVE", "AUGMENT", "GENERATE", "On Fridays [1]"):
        assert step in output


def test_explain_stops_when_nothing_is_found(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["ask", "zebra?", "--explain"]) == 0
    output = capsys.readouterr().out
    assert "it is not asked" in output
    assert "I could not find that in the handbook." in output
    assert "GENERATE" not in output


def test_search_does_not_use_the_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, ModelError("the model was used"))
    assert cli.main(["search", "coffee"]) == 0
    assert "kitchen.md > Coffee machine" in capsys.readouterr().out


def test_problems_are_explained_in_one_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, ModelError("The model is asleep."))
    assert cli.main(["ask", "dogs?"]) == 1
    assert capsys.readouterr().err == "Error: The model is asleep.\n"


def test_empty_question_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["ask", "  "])
    assert caught.value.code == 2
    assert "please type a question" in capsys.readouterr().err


@pytest.fixture
def evaluation_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A copy of the test questions, so that tests can save a score next to them."""
    shutil.copy(TEST_QUESTIONS, tmp_path)
    monkeypatch.setenv("EVALUATION_FOLDER", str(tmp_path))
    return tmp_path


def test_evaluate_shows_search_score_without_the_model(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, ModelError("the model was used"))
    assert cli.main(["evaluate"]) == 0
    output = capsys.readouterr().out
    assert "1/2" in output  # "dogs" is found, "puppy" is not
    assert "Can I bring my puppy?" in output


def test_evaluate_answers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, "On Fridays [1]")
    assert cli.main(["evaluate", "--answers"]) == 0
    output = capsys.readouterr().out
    assert "ok    When may dogs come to the office?" in output
    assert "WRONG Can I bring my puppy?" in output
    assert "ok    Where is the zebra?" in output
    assert "2/3" in output


def test_check_fails_when_search_gets_worse(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    assert cli.main(["evaluate", "--save"]) == 0
    assert cli.main(["evaluate", "--check"]) == 0

    # Break the search on purpose.
    monkeypatch.setattr("handbook_assistant.assistant.search", lambda *arguments: [])
    assert cli.main(["evaluate", "--check"]) == 1
    assert "Search got worse" in capsys.readouterr().err
