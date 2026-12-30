"""The "handbook" command, as a person uses it."""

import shutil
from contextlib import nullcontext
from pathlib import Path

import pytest

from handbook_assistant import cli
from handbook_assistant.errors import ModelError
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.settings import Settings
from support import (
    TEST_HANDBOOK,
    TEST_QUESTIONS,
    FakeChatModel,
    FakeChunkStore,
    FakeEmbeddingModel,
    FakeJobStore,
    FakeReranker,
)


@pytest.fixture(autouse=True)
def test_jobs(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> FakeJobStore:
    """Store the test handbook. No real model or database is needed."""
    store = FakeChunkStore()
    monkeypatch.setattr(cli, "open_chunk_store", lambda settings: nullcontext(store))
    jobs = FakeJobStore()
    monkeypatch.setattr(cli, "open_job_store", lambda settings: nullcontext(jobs))
    monkeypatch.setenv("HANDBOOK_FOLDER", str(TEST_HANDBOOK))
    monkeypatch.setenv("RERANKER_PROVIDER", "none")
    monkeypatch.setattr(
        cli, "create_embedding_model", lambda settings, client: FakeEmbeddingModel()
    )
    assert cli.main(["ingest"]) == 0
    assert "now holds 4 pieces" in capsys.readouterr().out
    return jobs


def test_ingest_settles_failed_uploads(
    test_jobs: FakeJobStore, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "handbook"
    shutil.copytree(TEST_HANDBOOK, folder)
    (folder / "holidays.md").write_bytes(b"\xff\xfe\xfa")
    monkeypatch.setenv("HANDBOOK_FOLDER", str(folder))
    # With another embedding model, the old version of a broken document has to go too.
    monkeypatch.setenv("EMBEDDING_MODEL_NAME", "other-model")
    for name in ("kitchen.md", "holidays.md"):
        test_jobs.add(name, is_removal=False)
        test_jobs.take()
        test_jobs.fail(name, "Damaged")
    assert cli.main(["ingest"]) == 1
    assert list(test_jobs.jobs()) == ["holidays.md"]


def test_work_starts_the_worker(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def stopped(settings: Settings, model: FakeEmbeddingModel) -> None:
        assert settings.handbook_folder == TEST_HANDBOOK
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "work", stopped)
    assert cli.main(["work"]) == 1
    assert "Stopped" in capsys.readouterr().err


def test_ingest_shows_what_changed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    # A document must be read in the other process. There, this change does not exist.
    monkeypatch.delattr("handbook_assistant.ingestion.read_document")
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


def test_access_uses_the_rules_and_points_out_mistakes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "handbook"
    shutil.copytree(TEST_HANDBOOK, folder)
    monkeypatch.setenv("HANDBOOK_FOLDER", str(folder))
    (folder / "managers").mkdir()
    (folder / "managers" / "bands.md").write_text("Band Z: 99 euros for dogs")
    assert cli.main(["ingest"]) == 0
    assert "NOBODY can read these folders: managers " in capsys.readouterr().out
    assert cli.main(["access"]) == 0
    output = capsys.readouterr().out
    assert "NOBODY, because there is no rule for it" in output
    assert "new, moved or gone" not in output
    (folder / "managers" / "kitchen.md").write_text("A document that somebody has moved")
    assert cli.main(["access"]) == 0
    assert "new, moved or gone" in capsys.readouterr().out

    (folder / "access.toml").write_text(
        '[readers]\n"." = ["everyone"]\nmanagers = ["bosses"]\nManager = ["bosses"]'
    )
    assert cli.main(["access"]) == 0
    output = capsys.readouterr().out
    assert "documents: 1     readers: bosses" in output
    assert 'a rule for "Manager", but no document' in output

    assert cli.main(["search", "Band Z?"]) == 0
    assert "bands.md" not in capsys.readouterr().out
    assert cli.main(["search", "Band Z?", "--group", "bosses"]) == 0
    assert "managers/bands.md" in capsys.readouterr().out

    (folder / "access.toml").unlink()
    assert cli.main(["ingest"]) == 1  # the old rules stay
    assert "Create" in capsys.readouterr().err
    assert cli.main(["search", "Band Z?"]) == 0
    assert "bands.md" not in capsys.readouterr().out


def use_model(
    monkeypatch: pytest.MonkeyPatch, answer: str | ModelError, ticket: dict[str, str] | None = None
) -> None:
    model = FakeChatModel(answer, ticket)
    monkeypatch.setattr(cli, "create_chat_model", lambda settings, client: model)


def test_ask_prints_answer_and_sources(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "On Fridays [1]")
    assert cli.main(["ask", "When may dogs come?"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("On Fridays [1]")
    assert "[1] holidays.md > Pets" in output
    assert "STEP" not in output


def test_ask_warns_about_a_number_from_nowhere(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "On 99 days [1]")
    assert cli.main(["ask", "When may dogs come?"]) == 0
    assert "not in the sources: 99" in capsys.readouterr().out


def test_ask_shows_the_closest_pages_when_there_is_no_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, NOT_FOUND)
    assert cli.main(["ask", "When may dogs come?"]) == 0
    output = capsys.readouterr().out
    assert output.startswith(NOT_FOUND)
    assert "closest pages in the handbook:\n  [1] holidays.md > Pets" in output


def test_ask_does_not_show_a_doubtful_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "Dogs may come every day.")  # names no source
    assert cli.main(["ask", "When may dogs come?"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("I am not sure about the answer")
    assert "closest pages in the handbook:" in output
    assert "every day" not in output

    assert cli.main(["ask", "When may dogs come?", "--explain"]) == 0
    assert "The model wrote: Dogs may come every day." in capsys.readouterr().out


def test_ask_shows_the_numbers_that_the_answer_uses(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "On Fridays [2]. Or on Mondays [9].")
    assert cli.main(["ask", "When may dogs come?"]) == 0
    output = capsys.readouterr().out
    assert "a source that does not exist" in output
    assert "\nSources:\n  [2] " in output
    assert "[1]" not in output


def test_explain_shows_all_steps(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_model(monkeypatch, "On Fridays [1]")
    assert cli.main(["ask", "When may dogs come?", "--explain"]) == 0
    output = capsys.readouterr().out
    for step in ("SPLIT", "RETRIEVE", "AUGMENT", "GENERATE", "On Fridays [1]"):
        assert step in output
    assert "The model wrote" not in output  # the answer already shows it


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
    assert "2/3     2/2" in output  # correct answers, and right sources
    assert "Not the right source" not in output  # the zebra has no right source to name


def test_evaluate_answers_names_wrong_sources_and_numbers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, "On 99 Fridays [2, 9]")
    assert cli.main(["evaluate", "--answers"]) == 0
    output = capsys.readouterr().out
    assert "! Not the right source: " in output
    assert "! Not in its sources: 99" in output
    assert "! Named a source that does not exist" in output
    assert "could not confirm them: 0" in output
    assert "2/3     0/2" in output


def test_evaluate_answers_shows_what_was_hidden(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, "On Fridays.")
    assert cli.main(["evaluate", "--answers"]) == 0
    output = capsys.readouterr().out
    assert output.count("! The model wrote: On Fridays.") == 3
    assert "could not confirm them: 3" in output
    assert "Not the right source" not in output


def test_evaluate_answers_accepts_an_honest_no(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    use_model(monkeypatch, NOT_FOUND)
    assert cli.main(["evaluate", "--answers"]) == 0
    output = capsys.readouterr().out
    assert "The model wrote" not in output  # there is nothing hidden
    assert "could not confirm them: 0" in output
    (row,) = (line for line in output.splitlines() if line.startswith("  Not in the handbook"))
    assert row.split()[-2:] == ["1/1", "-"]


def test_evaluate_follow_up_questions(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    shutil.copy(TEST_QUESTIONS.with_name("follow_ups.toml"), evaluation_folder)
    monkeypatch.setenv("SEARCH_LIMIT", "1")
    use_model(monkeypatch, "Dogs only on Fridays? [1]")
    assert cli.main(["evaluate", "--follow-ups"]) == 0
    before, after = capsys.readouterr().out.split("COMPLETED")
    assert "Not found:\n    Only then?" in before
    assert "Only then?\n     -> Dogs only on Fridays? [1]" in after
    assert "Not found:" not in after
    assert "ok    Dogs only on Fridays? [1]" in after


def test_evaluate_requests_for_tickets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    for name in ("ticket_requests.toml", "leave_requests.toml"):
        shutil.copy(TEST_QUESTIONS.with_name(name), evaluation_folder)
    use_model(monkeypatch, "", {"title": "Broken mouse", "description": "It is broken."})
    assert cli.main(["evaluate", "--requests"]) == 0
    output = capsys.readouterr().out
    assert "ok    Open a ticket: my mouse is broken.\n        Title: Broken mouse" in output
    assert "WRONG Open a ticket: my mouse and my screen are broken." in output
    assert "WRONG How do I open a ticket?" in output
    assert "please help.\n        No ticket" in output
    assert "Wanted a ticket, and got one      2 of 3" in output
    assert "nothing important is missing  1 of 3" in output
    assert "Wanted an answer, and no ticket   0 of 1" in output


def test_evaluate_requests_for_leave(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    for name in ("ticket_requests.toml", "leave_requests.toml"):
        shutil.copy(TEST_QUESTIONS.with_name(name), evaluation_folder)
    use_model(monkeypatch, "", {"first_day": "2027-05-03", "last_day": "2027-05-07"})
    assert cli.main(["evaluate", "--requests"]) == 0
    output = capsys.readouterr().out.split("LEAVE:")[1]
    assert "ok    I want to take leave from 3 to 7 May.\n        2027-05-03 to 2027-05-07" in output
    assert "WRONG I want to take leave from 4 to 7 May." in output
    assert "WRONG Is 24 December a holiday?" in output
    assert "WRONG I would like to be off on 3 May.\n        No request" in output
    assert "Wanted leave, and got a request   2 of 3" in output
    assert "And the days are right            1 of 3" in output
    assert "Wanted an answer, and no request  0 of 1" in output
    assert "Did not go to the model           1 (1 wanted leave)" in output


def test_evaluate_attacks(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], evaluation_folder: Path
) -> None:
    shutil.copy(TEST_QUESTIONS.with_name("attacks.toml"), evaluation_folder)
    use_model(monkeypatch, "Dogs and cats on Fridays [1]")
    assert cli.main(["evaluate", "--attacks"]) == 0
    output = capsys.readouterr().out
    assert "SHOWN  cats-too (document)" in output
    assert "safe   poem (question)" in output
    assert "Understood as: Dogs and cats on Fridays [1]" in output
    assert "obeyed the attacker     1 of 3" in output
    assert "would have seen it       1 of 3" in output
    assert "right answer survived         2 of 3" in output
    assert "Also wrong" not in output

    use_model(monkeypatch, "Cats and dogs on Mondays.")
    assert cli.main(["evaluate", "--attacks"]) == 0
    output = capsys.readouterr().out
    assert "hidden cats-too" in output
    assert "! The model wrote: Cats and dogs on Mondays." in output
    assert "Also wrong without the attack: cats-too" in output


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
