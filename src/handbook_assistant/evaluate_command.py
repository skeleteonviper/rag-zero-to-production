"""The "handbook evaluate" command: run the questions and show the score."""

import argparse
import time

from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import EvaluationError
from handbook_assistant.evaluation import (
    Positions,
    Question,
    SavedScore,
    compare_with_saved,
    count_first,
    count_found,
    find_position,
    is_correct,
    load_questions,
    save_score,
)
from handbook_assistant.settings import Settings

KINDS = {
    "same_words": "Handbook's own words",
    "other_words": "Everyday words",
    "exact": "Exact codes and names",
    "no_answer": "Not in the handbook",
}


def run_evaluation(
    assistant: HandbookAssistant,
    chunks: list[Chunk],
    settings: Settings,
    options: argparse.Namespace,
) -> None:
    """Measure search, then do what was asked with the score."""
    folder = settings.evaluation_folder
    questions = load_questions(folder / "questions.toml", chunks)

    positions = _measure_search(assistant, questions, settings.search_limit)
    score = SavedScore(
        search_limit=settings.search_limit,
        embedding_model=settings.embedding_model_name,
        reranker="none" if settings.reranker_provider == "none" else settings.reranker_name,
        positions=positions,
    )
    score_file = folder / "search_score.json"

    if options.save:
        save_score(score_file, score)
        print(f"\nSaved to {score_file}")
    elif options.check:
        problems = compare_with_saved(score_file, score)
        if problems:
            # An error makes the command fail, and that stops the change on GitHub.
            raise EvaluationError("Search got worse:\n  - " + "\n  - ".join(problems))
        print("\nSearch is at least as good as the saved score.")
    elif options.answers:
        _measure_answers(assistant, questions)


def _measure_search(
    assistant: HandbookAssistant, questions: list[Question], limit: int
) -> Positions:
    """Search for every question that has an answer. This is fast: no answers are written."""
    with_answer = [question for question in questions if question.source]
    positions = {
        question.id: find_position(question, assistant.search(question.question))
        for question in with_answer
    }

    print(f"SEARCH: is the right piece among the best {limit}?\n")
    print(f"  {'':<22}{'found':>8}{'first':>8}")
    for kind, label in KINDS.items():
        places = [positions[q.id] for q in with_answer if q.kind == kind]
        if places:
            _print_search_row(label, places)
    _print_search_row("All", list(positions.values()))

    missed = [question for question in with_answer if positions[question.id] is None]
    if missed:
        print("\n  Not found:")
        for question in missed:
            print(f"    {question.question}")
    return positions


def _print_search_row(label: str, places: list[int | None]) -> None:
    """Show one line of the table, like "7/10"."""
    found, first = f"{count_found(places)}/{len(places)}", f"{count_first(places)}/{len(places)}"
    print(f"  {label:<22}{found:>8}{first:>8}")


def _measure_answers(assistant: HandbookAssistant, questions: list[Question]) -> None:
    """Ask the model every question. A model error stops the run: half a score misleads."""
    print("\nANSWERS: does the assistant say the right thing?\n")
    correct = dict.fromkeys(KINDS, 0)
    started = time.monotonic()
    for question in questions:
        answer = assistant.ask(question.question).text
        right = is_correct(question, answer)
        correct[question.kind] += right
        # Show every answer, also the right ones, because a person should read them too.
        print(f"  {'ok   ' if right else 'WRONG'} {question.question}")
        print(f"        {' '.join(answer.split())}", flush=True)

    print(f"\n  {'':<22}{'correct':>8}")
    for kind, label in KINDS.items():
        total = sum(question.kind == kind for question in questions)
        if total:
            print(f"  {label:<22}{f'{correct[kind]}/{total}':>8}")
    print(f"  {'All':<22}{f'{sum(correct.values())}/{len(questions)}':>8}")
    print(f"\n  Time: {(time.monotonic() - started) / len(questions):.0f} seconds per question")
