"""The "handbook" command, as a person uses it."""

import shutil
from contextlib import nullcontext
from pathlib import Path

import pytest

from handbook_assistant import cli
from handbook_assistant.errors import ModelError
from support import (
    TEST_HANDBOOK,
    TEST_QUESTIONS,
    FakeChatModel,
    FakeChunkStore,
    FakeEmbeddingModel,
    FakeReranker,
)


@pytest.fixture(autouse=True)
def test_handbook(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Store the test handbook. No real model or database is needed."""
    store = FakeChunkStore()
    monkeypatch.setattr(cli, "open_chunk_store", lambda settings: nullcontext(store))
    monkeypatch.setenv("HANDBOOK_FOLDER", str(TEST_HANDBOOK))
    monkeypatch.setenv("RERANKER_PROVIDER", "none")
    monkeypatch.setattr(
        cli, "create_embedding_model", lambda settings, client: FakeEmbeddingModel()
    )
    assert cli.main(["ingest"]) == 0
    assert "now holds 4 pieces" in capsys.readouterr().out


def test_ingest_shows_what_changed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    shutil.copytree(TEST_HANDBOOK, tmp_path / "handbook")
    monkeypatch.setenv("HANDBOOK_FOLDER", str(tmp_path / "handbook"))
    (tmp_path / "handbook" / "kitchen.md").unlink()
    (tmp_path / "handbook" / "holidays.md").write_bytes(b"\xff\xfe\xfa")
    (tmp_path / "handbook" / "new.txt").write_text("A new rule.")
    assert cli.main(["ingest"]) == 1  # not everything could be read
    output = capsys.readouterr()
    assert "removed  kitchen.md" in output.out
    assert "added    new.txt" in output.out
    assert "holidays.md: It is not saved as UTF-8" in output.err


def use_model(monkeypatch: pytest.MonkeyPatch, answer: str | ModelError) -> None:
    monkeypatch.setattr(cli, "create_chat_model", lambda settings, client: FakeChatModel(answer))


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


def test_search_does_not_write_an_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, ModelError("the model was used"))
    assert cli.main(["search", "coffee"]) == 0
    assert "kitchen.md > Coffee machine" in capsys.readouterr().out


def test_search_uses_the_reranker_and_shows_its_places(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reranker = FakeReranker("Fridays")  # it does not agree with the search
    monkeypatch.setattr(cli, "create_reranker", lambda settings, client: reranker)
    assert cli.main(["search", "coffee"]) == 0
    assert reranker.question == "coffee"
    rows = [line.split(maxsplit=3) for line in capsys.readouterr().out.splitlines()[1:]]
    places = {source: (meaning, words, judged) for meaning, words, judged, source in rows}
    assert places["kitchen.md > Coffee machine"] == ("1", "1", "2")
    assert places["holidays.md > Pets"][1:] == ("-", "1")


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


def test_evaluate_shows_search_score_without_answers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, ModelError("the model was used"))
    assert cli.main(["evaluate"]) == 0
    output = capsys.readouterr().out
    assert "2/2" in output
    assert "Not found" not in output


def test_evaluate_answers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, "On Fridays [1]")
    assert cli.main(["evaluate", "--answers"]) == 0
    output = capsys.readouterr().out
    assert "ok    When may dogs come to the office?" in output
    assert "ok    Can I bring my puppy?" in output
    assert "WRONG Where is the zebra?" in output  # the answer should be "not found"
    assert "2/3" in output


def test_check_fails_when_search_gets_worse(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    monkeypatch.setenv("SEARCH_LIMIT", "1")  # the test handbook is small, so look at one piece
    assert cli.main(["evaluate", "--save"]) == 0
    assert '"reranker": "none"' in (evaluation_folder / "search_score.json").read_text()
    assert cli.main(["evaluate", "--check"]) == 0

    # Break the search on purpose: this model no longer knows the word "puppy".
    monkeypatch.setattr(FakeEmbeddingModel, "TOPICS", (("cat",), ("coffee",), ("closing",)))
    capsys.readouterr()
    assert cli.main(["evaluate", "--check"]) == 1
    output = capsys.readouterr()
    assert "Search got worse" in output.err
    assert "Not found" in output.out
