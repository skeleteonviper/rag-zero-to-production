"""The "handbook" command: ask questions in a terminal, or start the chat page and the web API."""

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from contextlib import closing
from uuid import UUID

from handbook_assistant.access import EVERYONE, Reader, folder_of, read_rules
from handbook_assistant.answer_check import Answer, Outcome
from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.audit_store import open_audit_store
from handbook_assistant.chat_model import create_chat_model
from handbook_assistant.chunk_store import ChunkStore, open_chunk_store
from handbook_assistant.conversation_store import UnhelpfulAnswer, open_conversation_store
from handbook_assistant.database import connect
from handbook_assistant.database_accounts import set_accounts
from handbook_assistant.documents import ReadingProcess, find_documents
from handbook_assistant.embedding_model import create_embedding_model
from handbook_assistant.errors import DocumentError, HandbookAssistantError
from handbook_assistant.evaluate_command import run_evaluation
from handbook_assistant.ingestion import IngestReport, ingest
from handbook_assistant.job_store import open_job_store
from handbook_assistant.logs import log_with_time
from handbook_assistant.model_service import open_client
from handbook_assistant.prompt import build_prompt
from handbook_assistant.reranker import create_reranker
from handbook_assistant.search import HandbookSearch, Match
from handbook_assistant.session_store import open_session_store
from handbook_assistant.settings import Settings, load_settings
from handbook_assistant.visible import visible_text
from handbook_assistant.worker import work


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command. Returns 0 when all went well, and 1 when something went wrong."""
    # Some Windows terminals cannot show every character. Show "?" instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    # Show warnings from every part of the application, such as a document we cannot read.
    logging.basicConfig(format="Warning: %(message)s", level=logging.WARNING)

    options = _read_arguments(arguments)
    try:
        _run(options)
    except HandbookAssistantError as error:
        # An expected problem: explain it, without a page of technical details.
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 1
    return 0


def _read_arguments(arguments: Sequence[str] | None) -> argparse.Namespace:
    """Describe the command and read what the person typed."""
    parser = argparse.ArgumentParser(
        prog="handbook", description="Ask the company handbook a question."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    update = commands.add_parser("ingest", help="store new and changed documents")
    update.add_argument("--all", action="store_true", help="prepare unchanged documents again too")
    update.add_argument(
        "--remove-many", action="store_true", help="allow removing most of the handbook"
    )

    commands.add_parser("access", help="use the rules in access.toml, and show who may read what")

    commands.add_parser(
        "accounts",
        help="give the server, the worker and the backups their own accounts in the database",
    )

    commands.add_parser(
        "work", help="prepare uploaded documents in the background, and delete what is too old"
    )

    ask = commands.add_parser("ask", help="answer a question")
    ask.add_argument("question", type=_question)
    ask.add_argument("--explain", action="store_true", help="show what happens at every step")

    find = commands.add_parser("search", help="show the best pieces, without writing an answer")
    find.add_argument("question", type=_question)
    for reading in (ask, find):
        reading.add_argument(
            "--group",
            action="append",
            default=[],
            help="also read what this group may read",
        )

    evaluate = commands.add_parser("evaluate", help="measure quality with known questions")
    choice = evaluate.add_mutually_exclusive_group()
    choice.add_argument("--answers", action="store_true", help="also test the answers (slow)")
    choice.add_argument("--follow-ups", action="store_true", help="test follow-up questions (slow)")
    choice.add_argument("--attacks", action="store_true", help="try known attacks (slow)")
    choice.add_argument("--requests", action="store_true", help="test requests for actions (slow)")
    choice.add_argument("--check", action="store_true", help="fail if search got worse")
    choice.add_argument("--save", action="store_true", help="save this search score to compare")

    commands.add_parser("users", help="show everybody who has signed in")
    for command, about in (
        ("block", "shut a user out at once, for example when somebody leaves the company"),
        ("unblock", "let a user in again"),
        ("forget", "delete everything about a user, for example after they have left"),
    ):
        change = commands.add_parser(command, help=about)
        change.add_argument("user", type=UUID, help='the id that "handbook users" shows')

    audit = commands.add_parser("audit", help="show who did what")
    audit.add_argument("--user", type=UUID, help="only this user")
    audit.add_argument("--days", type=_count, default=7, help="how far back (default: 7)")
    audit.add_argument("--most", type=_count, default=200, help="how many lines (default: 200)")

    ratings = commands.add_parser("ratings", help="show the answers that did not help people")
    ratings.add_argument("--days", type=_count, default=7, help="how far back (default: 7)")
    ratings.add_argument("--most", type=_count, default=50, help="how many (default: 50)")
    ratings.add_argument(
        "--as-questions",
        action="store_true",
        help="write them in the format of the question set, for a person to complete",
    )

    server = commands.add_parser(
        "serve", help="start the chat page and the web API on this computer"
    )
    server.add_argument("--port", type=_port, default=8000, help="its number (default: 8000)")
    return parser.parse_args(arguments)


def _count(text: str) -> int:
    """Accept a useful number only."""
    if not text.isascii() or not text.isdigit() or not 1 <= int(text) <= 100_000:
        raise argparse.ArgumentTypeError("must be a number from 1 to 100000")
    return int(text)


def _question(text: str) -> str:
    """Refuse an empty question."""
    text = visible_text(text).strip()
    if not text:
        raise argparse.ArgumentTypeError("please type a question")
    return text


def _port(text: str) -> int:
    """Refuse a number that cannot be a port."""
    if not text.isdecimal() or not 1 <= int(text) <= 65535:
        raise argparse.ArgumentTypeError("please type a number from 1 to 65535")
    return int(text)


def _run(options: argparse.Namespace) -> None:
    """Put the parts together, then do what was asked."""
    settings = load_settings()
    if options.command == "serve":
        # Loading the web packages takes a moment, so the other commands do without them.
        from handbook_assistant.api import serve

        serve(settings, options.port)
        return

    if options.command == "work":
        with open_client(settings) as client:
            log_with_time()
            work(settings, create_embedding_model(settings, client))
        return

    if options.command == "accounts":
        with closing(connect(settings)) as connection:
            set_accounts(connection, settings)
        print("The accounts of the server, the worker and the backups are up to date.")
        return
    if options.command == "audit":
        _print_audit(settings, options)
        return
    if options.command == "ratings":
        _print_ratings(settings, options)
        return
    if options.command in ("users", "block", "unblock", "forget"):
        _manage_users(settings, options)
        return

    # "with" closes both connections when we are done, also after an error.
    with open_client(settings) as client, open_chunk_store(settings) as store:
        if options.command == "access":
            _load_rules(settings, store)
            _print_rules(store)
            if find_documents(settings.handbook_folder).keys() != store.documents().keys():
                print(
                    "\nSome documents are new, moved or gone, or could not be read. "
                    "To bring them up to date: uv run handbook ingest"
                )
            return

        embedding_model = create_embedding_model(settings, client)
        if options.command == "ingest":
            # First the rules. So a new secret document is never there with the old rules.
            _load_rules(settings, store)
            with open_job_store(settings) as jobs:
                failed = [name for name, job in jobs.jobs().items() if job.status == "failed"]
            with ReadingProcess() as reading:
                report = ingest(
                    settings,
                    embedding_model,
                    store,
                    everything=options.all,
                    remove_many=options.remove_many,
                    progress=_show_progress,
                    read=reading.read,
                )
            # If a document is fine now, an upload that failed earlier needs no attention.
            fine = {*report.added, *report.changed, *report.unchanged, *report.removed}
            with open_job_store(settings) as jobs:
                jobs.settle([name for name in failed if name in fine - report.failed.keys()])
            closed = {folder_of(name) for name in store.documents()} - store.rules().keys()
            if closed:
                names = ", ".join(sorted(closed))
                print(f"NOBODY can read these folders: {names} (see: uv run handbook access)")
            _print_report(report, store.count_chunks())
            return

        # Whoever can run this command also has the password of the database. So "--group" is only
        # for trying the rules, and protects nothing.
        reader = Reader(frozenset(getattr(options, "group", [])))
        reranker = create_reranker(settings, client)
        search = HandbookSearch(store, reader, embedding_model, reranker, settings)
        chat_model = create_chat_model(settings, client)
        assistant = HandbookAssistant(search, chat_model, settings.search_limit)
        if options.command == "evaluate":
            run_evaluation(assistant, store.read_as(reader).chunks(), settings, options)
            return

        matches = assistant.search(options.question)
        if options.command == "search":
            _print_matches(matches)
            return
        if options.explain:
            _print_steps(store.count_chunks(), options.question, matches)
        answer = assistant.answer(options.question, matches)

    if options.explain and answer.outcome is not Outcome.ANSWERED:
        print(f"The model wrote: {answer.model_text}\n")
    _print_answer(answer)


def _load_rules(settings: Settings, store: ChunkStore) -> None:
    """Copy the rules from access.toml to the database. When they are wrong, the old ones stay."""
    store.set_rules(read_rules(settings.handbook_folder))


def _print_rules(store: ChunkStore) -> None:
    """Show who may read each folder. Point out what looks like a typing mistake."""
    documents = [folder_of(name) for name in store.documents()]
    rules = store.rules()
    for folder in sorted(rules.keys() | set(documents)):
        nobody = "NOBODY" if folder in rules else "NOBODY, because there is no rule for it"
        readers = ", ".join(rules.get(folder, ())) or nobody
        print(f"  {folder:<16} documents: {documents.count(folder):<4}  readers: {readers}")
    for folder in sorted(rules.keys() - set(documents)):
        print(f'\nThere is a rule for "{folder}", but no document. Is the name right?')
    print(f'\n"{EVERYONE}" means everybody who can sign in.')


def _manage_users(settings: Settings, options: argparse.Namespace) -> None:
    """Show the users, or change something about one of them."""
    with open_session_store(settings) as store:
        if options.command == "forget":
            store.forget(options.user)
            print(
                "The account, all conversations, tickets and leave requests are deleted. The "
                "record keeps only the id. If the login service still knows them, they can come "
                "back as a new user."
            )
        elif options.command != "users":
            store.block(options.user, blocked=options.command == "block")
        for account in store.accounts():
            state = "blocked" if account.is_blocked else "       "
            seen = f"{account.last_login_at:%Y-%m-%d}"
            print(f"{account.id}  {state}  {seen}  {account.name} <{account.email}>")


def _print_audit(settings: Settings, options: argparse.Namespace) -> None:
    """Show the record, newest line last. Names are only in the list of users."""
    with open_audit_store(settings) as store:
        events = store.latest(options.days, options.user, options.most)
    for event in events:
        who = event.user_id or "a command or the worker"
        when = event.happened_at.astimezone()  # the time on this computer
        line = f"{when:%Y-%m-%d %H:%M}  {who}  {event.action}  {', '.join(event.about)}"
        print(line.rstrip())
    if len(events) == options.most:
        print(f"There may be more. These are the newest {options.most}. See: --most")


def _print_ratings(settings: Settings, options: argparse.Namespace) -> None:
    """Show the answers that did not help, newest last. We do not show who has asked."""
    with open_conversation_store(settings) as store:
        answers = store.unhelpful(options.days, options.most)
        counts = store.count_ratings()
    if options.as_questions:
        _print_as_questions(answers)
        return
    for one in answers:
        when = one.rated_at.astimezone()
        print(f"--- {when:%Y-%m-%d %H:%M}  {one.reason}")
        print(f"Question: {one.question}")
        if one.understood_as != one.question:
            print(f"Understood as: {one.understood_as}")
        print(f"Answer: {one.answer}")
        print(f"Pages: {'; '.join(one.pages) or 'none'}")
        if one.comment:
            print(f"Comment: {one.comment}")
        print()
    if len(answers) == options.most:
        print(f"There may be more. These are the newest {options.most}. See: --most")
    print(f"Rated in the last 7 days: {counts['helpful']} helpful, {counts['unhelpful']} not.")


def _print_as_questions(answers: list[UnhelpfulAnswer]) -> None:
    """Write entries for data/evaluation/questions.toml. The exam refuses them until complete.

    A program cannot do the rest. Only a person can say what the right answer is, and find
    something private in a question.
    """
    print(
        "# Questions from people who were not helped. Before you copy one to questions.toml:\n"
        "# take out names and everything private, and fill in the kind, the source and the facts."
    )
    for one in answers:
        # The text of a JSON string is also right in TOML.
        question = json.dumps(one.understood_as, ensure_ascii=False)
        print(f'\n[[questions]]\nid = "rated-{one.answer_id.hex[:8]}"\nkind = ""')
        print(f'question = {question}\nsource = ""\nfacts = []')


def _print_answer(answer: Answer) -> None:
    """Show the answer, what a person should check, and where to read more."""
    print(answer.text)
    if answer.unknown_numbers:
        numbers = ", ".join(answer.unknown_numbers)
        print(f"\nPlease check: these numbers are not in the sources: {numbers}")
    if answer.names_missing_source:
        print("\nPlease check: a part of this answer named a source that does not exist.")
    if answer.contacts:
        print(
            "\nCheck this contact before you use it, and never send your password to anybody: "
            + ", ".join(answer.contacts)
        )
    if answer.sources:
        found = answer.outcome is Outcome.ANSWERED
        print("\nSources:" if found else "\nThe closest pages in the handbook:")
        for source in answer.sources:
            print(f"  [{source.number}] {source.chunk.source}")


def _show_progress(what: str, name: str) -> None:
    """Show each change as soon as it is stored."""
    if what != "unchanged":
        print(f"  {what:<8} {name}", flush=True)


def _print_report(report: IngestReport, pieces: int) -> None:
    """Show the result, and fail when a document could not be read."""
    print(f"{len(report.unchanged)} unchanged. The database now holds {pieces} pieces.")
    if report.failed:
        problems = "\n".join(f"  - {name}: {reason}" for name, reason in report.failed.items())
        raise DocumentError(
            f"These documents could not be read, so they were not updated:\n{problems}"
        )


def _print_matches(matches: list[Match]) -> None:
    """Show the best pieces, and their place in each search. "-" means that it was not found."""
    print("  meaning  words  reranker")
    for match in matches:
        places = f"{match.meaning_place or '-':>7}  {match.words_place or '-':>5}"
        places += f"  {match.reranker_place or '-':>8}"
        print(f"  {places}  {match.chunk.source}")


def _print_steps(stored: int, question: str, matches: list[Match]) -> None:
    """Show steps 1 to 3, before the model starts to write."""
    print(f"--- STEP 1: SPLIT --- already done by ingestion: {stored} pieces in the database")

    print("\n--- STEP 2: RETRIEVE --- find the pieces by meaning and by words")
    _print_matches(matches)

    print("\n--- STEP 3: AUGMENT --- this is exactly what the model receives\n")
    prompt = build_prompt(question, [match.chunk for match in matches])
    print("\n".join(f"  | {line}" for line in prompt.splitlines()))
    # flush shows this line at once, so the wait does not look like a crash.
    print("\n--- STEP 4: GENERATE --- the model is writing, please wait...\n", flush=True)


if __name__ == "__main__":
    sys.exit(main())
