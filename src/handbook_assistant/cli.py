"""The "handbook" command, for asking questions in a terminal."""

import argparse
import sys
from collections.abc import Sequence

import httpx

from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.documents import Chunk, load_chunks
from handbook_assistant.errors import HandbookAssistantError
from handbook_assistant.evaluate_command import run_evaluation
from handbook_assistant.model import create_model
from handbook_assistant.prompt import build_prompt
from handbook_assistant.settings import load_settings


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command. Returns 0 when all went well, and 1 when something went wrong."""
    # Some Windows terminals cannot show every character. Show "?" instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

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

    ask = commands.add_parser("ask", help="answer a question")
    ask.add_argument("question", type=_question)
    ask.add_argument("--explain", action="store_true", help="show what happens at every step")

    find = commands.add_parser("search", help="show matching pieces, without using the model")
    find.add_argument("question", type=_question)

    evaluate = commands.add_parser("evaluate", help="measure quality with known questions")
    choice = evaluate.add_mutually_exclusive_group()
    choice.add_argument("--answers", action="store_true", help="also test the model (slow)")
    choice.add_argument("--check", action="store_true", help="fail if search got worse")
    choice.add_argument("--save", action="store_true", help="save this search score to compare")
    return parser.parse_args(arguments)


def _question(text: str) -> str:
    """Refuse an empty question."""
    if not text.strip():
        raise argparse.ArgumentTypeError("please type a question")
    return text.strip()


def _run(options: argparse.Namespace) -> None:
    """Put the parts together, then do what was asked."""
    settings = load_settings()
    chunks = load_chunks(settings.handbook_folder)

    # "with" closes the connection when we are done, also after an error.
    with httpx.Client(timeout=settings.model_timeout_seconds) as client:
        assistant = HandbookAssistant(chunks, create_model(settings, client), settings.search_limit)
        if options.command == "evaluate":
            run_evaluation(assistant, chunks, settings, options)
            return
        if options.command == "search":
            _print_matches(assistant, options.question)
            return

        if options.explain:
            _print_steps(assistant, chunks, options.question)
        answer = assistant.ask(options.question)

    print(answer.text)
    if answer.sources:
        print("\nSources given to the model:")
        for number, chunk in enumerate(answer.sources, 1):
            print(f"  [{number}] {chunk.source}")


def _print_matches(assistant: HandbookAssistant, question: str) -> None:
    """Show which pieces match, and why."""
    matches = assistant.search(question)
    for match in matches:
        words = ", ".join(match.shared_words)
        print(f"  score {match.score:.2f}  {match.chunk.source}  (matched: {words})")
    if not matches:
        print("  Nothing matched.")


def _print_steps(assistant: HandbookAssistant, chunks: list[Chunk], question: str) -> None:
    """Show steps 1 to 3, before the model starts to write."""
    print(f"--- STEP 1: SPLIT --- the handbook is cut into {len(chunks)} pieces")
    for chunk in chunks:
        print(f"  {chunk.source}")

    print("\n--- STEP 2: RETRIEVE --- find the pieces that match the question")
    _print_matches(assistant, question)
    found = [match.chunk for match in assistant.search(question)]
    if not found:
        print("\nThere is nothing to give to the model, so it is not asked.\n")
        return

    print("\n--- STEP 3: AUGMENT --- this is exactly what the model receives\n")
    print("\n".join(f"  | {line}" for line in build_prompt(question, found).splitlines()))
    # flush shows this line at once, so the wait does not look like a crash.
    print("\n--- STEP 4: GENERATE --- the model is writing, please wait...\n", flush=True)


if __name__ == "__main__":
    sys.exit(main())
