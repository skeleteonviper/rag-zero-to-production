"""Measure if the assistant notices when somebody wants a ticket.

Both mistakes cost something. A missed request is a small one: the person gets an answer, and below
it a button to write the ticket. A ticket that nobody wanted hides the answer.
"""

import tomllib
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from handbook_assistant.answer_check import Proposal
from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.errors import EvaluationError
from handbook_assistant.evaluation import contains_fact, explain
from handbook_assistant.ticket_proposal import may_want_ticket


class TicketRequest(BaseModel):
    """A message, and if it asks for a ticket."""

    model_config = ConfigDict(extra="forbid", frozen=True)  # refuse misspelled field names

    id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    wants_ticket: bool
    earlier: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()

    @model_validator(mode="after")
    def facts_need_a_ticket(self) -> Self:
        """Without a ticket, there is nothing that could contain a fact."""
        if self.facts and not self.wants_ticket:
            raise ValueError("cannot have facts when wants_ticket is false")
        return self


class TicketRequestSet(BaseModel):
    """The content of the file with messages."""

    model_config = ConfigDict(extra="forbid")
    requests: list[TicketRequest] = Field(min_length=1)


@dataclass(frozen=True)
class RequestResult:
    """What the assistant did with a message."""

    asked_model: bool  # False when no word of TICKET_WORDS was in the message
    proposal: Proposal | None
    right_choice: bool  # a ticket when the person wants one, and only then
    complete: bool  # and it says everything that it must


def load_ticket_requests(path: Path) -> list[TicketRequest]:
    """Read the messages, and refuse any that could give a false score."""
    requests = read_messages(path, TicketRequestSet).requests
    refuse_repeated([request.id for request in requests])
    return requests


def read_messages[Content: BaseModel](path: Path, kind: type[Content]) -> Content:
    """Read a file with messages. The exam in leave_exam.py uses this too."""
    try:
        return kind.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:  # ValueError covers wrong TOML and wrong fields
        raise EvaluationError(f"Could not use {path}:\n{explain(error)}") from None


def refuse_repeated(ids: list[str]) -> None:
    """Nobody could say which of two messages with the same id was wrong."""
    if repeated := sorted({name for name in ids if ids.count(name) > 1}):
        raise EvaluationError(f"These message ids are used twice: {', '.join(repeated)}")


def try_request(
    assistant: HandbookAssistant, words: Collection[str], request: TicketRequest
) -> RequestResult:
    """Send one message, and compare the choice with what the person wants."""
    proposal = assistant.propose_ticket(words, request.message, request.earlier)
    text = f"{proposal.title}\n{proposal.description}" if proposal else ""
    return RequestResult(
        may_want_ticket(words, request.message),
        proposal,
        right_choice=bool(proposal) == request.wants_ticket,
        complete=all(contains_fact(text, fact) for fact in request.facts),
    )
