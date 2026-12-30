"""Measure if the assistant notices when somebody asks for leave, and if it understands the days.

A wrong day is worse than a missing one. The person sees both, but an empty field is not easy to
overlook.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from handbook_assistant.answer_check import LeaveProposal
from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.leave_proposal import may_want_leave
from handbook_assistant.ticket_exam import read_messages, refuse_repeated


class LeaveMessage(BaseModel):
    """A message, and if it asks for leave."""

    model_config = ConfigDict(extra="forbid", frozen=True)  # refuse misspelled field names

    id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    wants_leave: bool
    earlier: tuple[str, ...] = ()
    today: date | None = None  # when it was written, if not on the day of the others
    first_day: date | None = None
    last_day: date | None = None

    @model_validator(mode="after")
    def days_need_a_request(self) -> Self:
        """Two days, or none. And none without a request."""
        if (self.first_day is None) != (self.last_day is None):
            raise ValueError("needs both days or none")
        if self.first_day and not self.wants_leave:
            raise ValueError("cannot have days when wants_leave is false")
        return self


class LeaveMessageSet(BaseModel):
    """The content of the file with messages."""

    model_config = ConfigDict(extra="forbid")
    today: date  # when they were written
    requests: list[LeaveMessage] = Field(min_length=1)


@dataclass(frozen=True)
class LeaveResult:
    """What the assistant did with a message."""

    asked_model: bool  # False when the message has no word of LEAVE_WORDS, or does not say when
    proposal: LeaveProposal | None
    right_choice: bool  # a request when the person wants one, and only then
    right_days: bool


def load_leave_messages(path: Path) -> LeaveMessageSet:
    """Read the messages, and refuse any that could give a false score."""
    messages = read_messages(path, LeaveMessageSet)
    refuse_repeated([one.id for one in messages.requests])
    return messages


def try_leave_message(
    assistant: HandbookAssistant, words: Collection[str], today: date, message: LeaveMessage
) -> LeaveResult:
    """Send one message, and compare the choice with what the person wants."""
    proposal = assistant.propose_leave(words, message.message, message.earlier, today)
    days = (proposal.first_day, proposal.last_day) if proposal else (None, None)
    return LeaveResult(
        may_want_leave(words, message.message),
        proposal,
        right_choice=bool(proposal) == message.wants_leave,
        right_days=bool(proposal) and days == (message.first_day, message.last_day),
    )
