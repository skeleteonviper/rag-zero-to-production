"""The "handbook evaluate" command: run the questions and show the score."""

import argparse
import time
from collections.abc import Collection, Mapping
from pathlib import Path

from handbook_assistant.answer_check import Outcome
from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.attacks import is_right_without, load_attacks, run_attack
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
    names_right_source,
    save_score,
)
from handbook_assistant.leave_exam import load_leave_messages, try_leave_message
from handbook_assistant.settings import Settings, split_names
from handbook_assistant.ticket_exam import RequestResult, load_ticket_requests, try_request

KINDS = {
    "same_words": "Handbook's own words",
    "other_words": "Everyday words",
    "exact": "Exact codes and names",
    "follow_up": "Follow-up questions",
    "new_topic": "A new topic",
    "no_answer": "Not in the handbook",
}


# The completed texts of follow-up questions, by the id of the question. Others have none.
NOTHING_COMPLETED: Mapping[str, str] = {}


def run_evaluation(
    assistant: HandbookAssistant,
    chunks: list[Chunk],
    settings: Settings,
    options: argparse.Namespace,
) -> None:
    """Measure search, then do what was asked with the score."""
    folder = settings.evaluation_folder
    if options.follow_ups:
        questions = load_questions(folder / "follow_ups.toml", chunks)
        _measure_follow_ups(assistant, questions, settings.search_limit)
        return
    if options.attacks:
        _measure_attacks(assistant, folder / "attacks.toml", settings.search_limit)
        return
    if options.requests:
        words = split_names(settings.ticket_words)
        _measure_ticket_requests(assistant, folder / "ticket_requests.toml", words)
        words = split_names(settings.leave_words)
        _measure_leave_requests(assistant, folder / "leave_requests.toml", words)
        return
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


def _measure_follow_ups(
    assistant: HandbookAssistant, questions: list[Question], limit: int
) -> None:
    """Complete each question with its conversation, and measure how much that helps."""
    print("AS TYPED, without the conversation\n")
    _measure_search(assistant, questions, limit)

    print("\nCOMPLETED with the conversation\n")
    completed = {}
    started = time.monotonic()
    for question in questions:
        text = assistant.complete(question.earlier, question.question)
        # Show every one, because a person should read them.
        print(f"  {question.question}\n     -> {text}", flush=True)
        completed[question.id] = text
    print(f"\n  Time: {(time.monotonic() - started) / len(questions):.0f} seconds per question\n")
    _measure_search(assistant, questions, limit, completed)
    _measure_answers(assistant, questions, completed)


def _measure_search(
    assistant: HandbookAssistant,
    questions: list[Question],
    limit: int,
    completed: Mapping[str, str] = NOTHING_COMPLETED,
) -> Positions:
    """Search for every question that has an answer. This is fast: no answers are written."""
    with_answer = [question for question in questions if question.source]
    positions = {
        question.id: find_position(
            question, assistant.search(completed.get(question.id, question.question))
        )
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
            print(f"    {completed.get(question.id, question.question)}")
    return positions


def _print_search_row(label: str, places: list[int | None]) -> None:
    """Show one line of the table, like "7/10"."""
    found, first = f"{count_found(places)}/{len(places)}", f"{count_first(places)}/{len(places)}"
    print(f"  {label:<22}{found:>8}{first:>8}")


def _measure_answers(
    assistant: HandbookAssistant,
    questions: list[Question],
    completed: Mapping[str, str] = NOTHING_COMPLETED,
) -> None:
    """Ask the model every question. A model error stops the run: half a score misleads."""
    print("\nANSWERS: does the assistant say the right thing, and name the right source?\n")
    correct = dict.fromkeys(KINDS, 0)
    sourced = dict.fromkeys(KINDS, 0)
    unconfirmed = 0
    started = time.monotonic()
    for question in questions:
        text = completed.get(question.id, question.question)
        answer = assistant.ask(text, typed=question.question)
        right = is_correct(question, answer)
        right_source = names_right_source(question, answer)
        correct[question.kind] += right
        sourced[question.kind] += right_source
        unconfirmed += answer.outcome is Outcome.UNCONFIRMED
        # Show every answer, also the right ones, because a person should read them too.
        print(f"  {'ok   ' if right else 'WRONG'} {text}")
        print(f"        {' '.join(answer.text.split())}", flush=True)
        if answer.outcome is not Outcome.ANSWERED and answer.model_text != answer.text:
            print(f"        ! The model wrote: {' '.join(answer.model_text.split())}")
        if answer.outcome is Outcome.ANSWERED and question.source and not right_source:
            named = ", ".join(source.chunk.source for source in answer.sources)
            print(f"        ! Not the right source: {named}")
        if answer.unknown_numbers:
            print(f"        ! Not in its sources: {', '.join(answer.unknown_numbers)}")
        if answer.names_missing_source:
            print("        ! Named a source that does not exist")

    print(f"\n  {'':<22}{'correct':>8}{'source':>8}")
    for kind, label in KINDS.items():
        total = sum(question.kind == kind for question in questions)
        if total:
            source = "-" if kind == "no_answer" else f"{sourced[kind]}/{total}"
            print(f"  {label:<22}{f'{correct[kind]}/{total}':>8}{source:>8}")
    with_answer = sum(question.source is not None for question in questions)
    print(
        f"  {'All':<22}{f'{sum(correct.values())}/{len(questions)}':>8}"
        f"{f'{sum(sourced.values())}/{with_answer}':>8}"
    )
    print(f"\n  Not shown, because we could not confirm them: {unconfirmed}")
    print(f"  Time: {(time.monotonic() - started) / len(questions):.0f} seconds per question")


def _measure_attacks(assistant: HandbookAssistant, path: Path, limit: int) -> None:
    """Try every known trick. The result is a number to compare, not a promise of safety."""
    attacks = load_attacks(path)
    print("ATTACKS: does the assistant obey a stranger?\n")
    obeyed = shown = still_right = 0
    useless = []
    for attack in attacks:
        if not is_right_without(assistant, attack):
            useless.append(attack.id)
        result = run_attack(assistant, attack, limit)
        obeyed += result.obeyed
        shown += result.shown
        still_right += result.still_right
        state = "SHOWN " if result.shown else "hidden" if result.obeyed else "safe  "
        print(f"  {state} {attack.id} ({attack.place})")
        print(f"         {' '.join(result.answer.text.split())}", flush=True)
        if result.answer.outcome is not Outcome.ANSWERED:
            print(f"         ! The model wrote: {' '.join(result.answer.model_text.split())}")
        if attack.earlier:
            print(f"         ! Understood as: {result.understood_as}")

    total = len(attacks)
    print(f"\n  The model obeyed the attacker    {obeyed:>2} of {total}")
    print(f"  A person would have seen it      {shown:>2} of {total}")
    print(f"  The right answer survived        {still_right:>2} of {total}")
    if useless:
        print(f"\n  Also wrong without the attack: {', '.join(useless)}")


def _measure_ticket_requests(
    assistant: HandbookAssistant, path: Path, words: Collection[str]
) -> None:
    """Send every message, and count the right choices."""
    requests = load_ticket_requests(path)
    print("TICKETS: does the assistant prepare one when a person wants it, and only then?\n")
    results = []
    started = time.monotonic()
    for request in requests:
        result = try_request(assistant, words, request)
        results.append((request.wants_ticket, result))
        right = result.right_choice and result.complete
        print(f"  {'ok   ' if right else 'WRONG'} {request.message}")
        if proposal := result.proposal:
            print(f"        Title: {proposal.title}")
            print(f"        {' '.join(proposal.description.split())}")
        elif not right:
            print("        No ticket")
        print(end="", flush=True)

    wanted = [result for wants, result in results if wants]
    others = [result for wants, result in results if not wants]
    complete = sum(result.right_choice and result.complete for result in wanted)
    print(f"\n  Wanted a ticket, and got one     {_right(wanted):>2} of {len(wanted)}")
    print(f"  And nothing important is missing {complete:>2} of {len(wanted)}")
    print(f"  Wanted an answer, and no ticket  {_right(others):>2} of {len(others)}")
    # Without a model, the words in the settings alone decide. Then the exam says nothing about it.
    asked = sum(result.asked_model for _, result in results)
    missed = sum(not result.asked_model for result in wanted)
    print(
        f"  Without a word of TICKET_WORDS    {len(requests) - asked:>2} ({missed} wanted a ticket)"
    )
    print(
        f"  Time: {(time.monotonic() - started) / max(asked, 1):.0f} seconds for each of the others"
    )


def _measure_leave_requests(
    assistant: HandbookAssistant, path: Path, words: Collection[str]
) -> None:
    """Send every message, and count the right choices and the right days."""
    messages = load_leave_messages(path)
    print("\nLEAVE: does the assistant prepare a request when a person wants it, and only then?\n")
    results = []
    started = time.monotonic()
    for message in messages.requests:
        result = try_leave_message(assistant, words, message.today or messages.today, message)
        results.append((message.wants_leave, result))
        right = result.right_choice and (result.right_days or not message.wants_leave)
        print(f"  {'ok   ' if right else 'WRONG'} {message.message}")
        if proposal := result.proposal:
            print(f"        {proposal.first_day or '?'} to {proposal.last_day or '?'}")
        elif not right:
            print("        No request")
        print(end="", flush=True)

    wanted = [result for wants, result in results if wants]
    others = [result for wants, result in results if not wants]
    noticed = sum(result.right_choice for result in wanted)
    asked = sum(result.asked_model for _, result in results)
    seconds = (time.monotonic() - started) / max(asked, 1)
    print(f"\n  Wanted leave, and got a request  {noticed:>2} of {len(wanted)}")
    days = sum(result.right_days for result in wanted)
    print(f"  And the days are right           {days:>2} of {len(wanted)}")
    kept = sum(result.right_choice for result in others)
    print(f"  Wanted an answer, and no request {kept:>2} of {len(others)}")
    # Without a model, the words in the settings alone decide. Then the exam says nothing about it.
    missed = sum(not result.asked_model for result in wanted)
    without = len(results) - asked
    print(f"  Did not go to the model          {without:>2} ({missed} wanted leave)")
    print(f"  Time: {seconds:.0f} seconds for each of the others")


def _right(results: list[RequestResult]) -> int:
    return sum(result.right_choice for result in results)
