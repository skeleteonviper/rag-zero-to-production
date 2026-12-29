"""Step 3, augment: put the pieces we found next to the question."""

from handbook_assistant.documents import Chunk

# The one sentence we use whenever the handbook has no answer.
NOT_FOUND = "I could not find that in the handbook."


def build_prompt(question: str, chunks: list[Chunk]) -> str:
    """Write the message for the model: the rules, the pieces, the question."""
    # Number each piece so that the model can point to it, like [1].
    sources = "\n\n".join(
        f"[{number}] {chunk.source}\n{chunk.text}" for number, chunk in enumerate(chunks, 1)
    )
    # Small models follow short, clear rules best. answer_check.py expects the source numbers and
    # the sentence at the end. After a change, measure: uv run handbook evaluate --answers
    return (
        "Answer an employee's question from the company rules in the sources below.\n"
        "- Use only the sources. Start with the answer, in one to three short sentences.\n"
        "- Put the number of the source, like [1], after each fact.\n"
        "- A rule that forbids something, or that covers all other cases, is an answer too.\n"
        "- If the question asks for two things and the sources tell only one, give that one "
        "and write that the handbook does not mention the other.\n"
        "- If the sources do not tell what was asked, do not explain that and do not mention "
        f'related rules. Reply only with this sentence: "{NOT_FOUND}"\n\n'
        f"SOURCES\n{sources}\n\nQUESTION\n{question}"
    )
