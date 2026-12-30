"""Prepare a request for annual leave when a person asks for one.

The two rules of ticket_proposal.py count here too: the model only fills in a form, and it sees
only what the person has typed. This action has more steps. After the person has sent the request,
a manager decides. No model takes part in that: see leave_store.py.
"""

import logging
import re
from collections.abc import Collection, Sequence
from datetime import date, timedelta
from uuid import uuid4

from handbook_assistant.answer_check import Answer, LeaveProposal, Outcome, Source
from handbook_assistant.chat_model import ChatModel, Tool
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import ModelError, ModelUnavailableError
from handbook_assistant.leave_store import wrong_dates
from handbook_assistant.prompt import one_line
from handbook_assistant.ticket_proposal import MESSAGES_TO_READ, has_word

log = logging.getLogger(__name__)

# It must stay true in the conversation after the person has sent the request.
PREPARED = (
    "I have prepared a leave request. Please check the dates. Nothing is sent until you send it, "
    "and then a manager decides."
)

# Models are bad at counting days. So they get a small calendar, for "from Monday to Wednesday".
CALENDAR_DAYS = 21

# The model has probably taken the wrong year when a day is longer ago than this.
LONG_AGO = timedelta(days=60)

A_WEEK = timedelta(days=6)  # from the first to the last day

MONTH = (
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june"
    r"|july|august|september|october|november|december)"
)

# Whoever asks for leave says when. "How many days of leave do I get?" has none of these, so it
# does not wait for a second call to the model.
WHEN = re.compile(
    r"\d|\b(today|tomorrow|next|this|christmas|easter)\b"
    r"|\b(mon|tues?|weds?|thu(rs?)?|fri|sat|sun|(mon|tues|wednes|thurs|fri|satur|sun)days?)\b"
    rf"|\b{MONTH}\b",
    re.IGNORECASE,
)

# The usual ways to write a year: 2027, 20270503, '27, "3 May 27", "May 3, 27", 3.5.27 or "this
# year". It also finds too much, such as "May 26". That is harmless: then we do not touch the date
# of the model.
YEAR = re.compile(
    r"\d{4}|['\u2018\u2019]\d\d|\byears?\b"
    rf"|\b{MONTH}[\s.,/-]*(\d{{1,2}}(st|nd|rd|th)?[\s.,/-]+)?\d\d(?!\d)"
    r"|\d[\s./-]+\d{1,2}[\s./-]+\d",
    re.IGNORECASE,
)

LEAVE = Tool(
    name="request_leave",
    description="Prepare a request for annual leave. The employee checks it before it is sent.",
    fields={
        "first_day": "The first day of leave as YYYY-MM-DD, or empty if the employee did not say",
        "last_day": "The last day of leave as YYYY-MM-DD, or empty if the employee did not say",
    },
)


def propose_leave(
    model: ChatModel, words: Collection[str], message: str, earlier: Sequence[str], today: date
) -> LeaveProposal | None:
    """Return a leave request when the person asks for one, or None.

    "Earlier" holds the messages that this person has typed before, oldest first.
    """
    if not may_want_leave(words, message):
        return None
    earlier = earlier[-MESSAGES_TO_READ:]
    prompt = _build_prompt(message, earlier, today)
    try:
        written = model.use_tool(prompt, LEAVE)
    except ModelUnavailableError:
        raise  # the person would wait a second time, and also get no answer
    except ModelError as error:
        # The person still gets an answer, and can write the request on the page for leave.
        log.warning("No leave request could be prepared: %s", error)
        return None
    if written is None:
        return None
    first_day, last_day = (_read_day(written.get(name, "")) for name in LEAVE.fields)
    if _has_old_year(first_day or last_day, [*earlier, message], today):
        first_day, last_day = _year_later(first_day), _year_later(last_day)
    # Better an empty field than a wrong date, which is easy to overlook. If one day is missing, we
    # can still check the other one, as if the person wanted a week or started today.
    start = first_day or today
    if wrong_dates(start, last_day or start + A_WEEK, today):
        first_day = last_day = None
    return LeaveProposal(uuid4(), first_day, last_day)


def show_leave(proposal: LeaveProposal, chunks: Sequence[Chunk]) -> Answer:
    """Turn a prepared request into an answer. The closest pages may have the rules for it."""
    sources = [Source(number, chunk) for number, chunk in enumerate(chunks, 1)]
    return Answer(PREPARED, Outcome.PROPOSED, sources, leave=proposal)


def may_want_leave(words: Collection[str], message: str) -> bool:
    """Does the message have one of the words, and also say when?"""
    return has_word(words, message) and bool(WHEN.search(message))


def _read_day(text: str) -> date | None:
    try:
        day = date.fromisoformat(text.strip())
    except ValueError:
        return None
    return day if 2000 < day.year < 3000 else None  # a model can also write the year 27


def _has_old_year(day: date | None, typed: Sequence[str], today: date) -> bool:
    """Has the model taken a year that is over, although the person did not write a year?

    In December, a small model often puts "3 May" into the year that is about to end. But a day that
    has just passed can be meant like this, so we do not touch it.
    """
    if not day or today - day < LONG_AGO:
        return False
    return not any(YEAR.search(text) for text in typed)


def _year_later(day: date | None) -> date | None:
    try:
        return day and day.replace(year=day.year + 1)
    except ValueError:
        return None  # 29 February


def _build_prompt(message: str, earlier: Sequence[str], today: date) -> str:
    """Write the message for the model."""
    before = "\n".join(f"- {one_line(one)}" for one in earlier) or "(none)"
    days = [today + timedelta(days=number) for number in range(CALENDAR_DAYS)]
    calendar = "\n".join(f"{day:%A} {day}" for day in days)
    # After a change, measure: uv run handbook evaluate --requests
    return (
        "Below is the last message of an employee to an assistant. Decide if the employee asks "
        "you to request annual leave for them now.\n"
        "- Call request_leave only when the employee wants to take days off, and wants you to "
        "ask for them.\n"
        "- A question is not such a request, also when it is about leave. Somebody who is ill, or "
        "who writes about the leave of another person, does not ask for it either. Then reply "
        "only with: NO\n"
        "- Take the days only from what the employee says. A date without a year is the next one "
        "after today. One single day is the first and the last day.\n\n"
        f"TODAY IS {today:%A} {today}. THE NEXT DAYS\n{calendar}\n\n"
        f"EARLIER MESSAGES\n{before}\n\nLAST MESSAGE\n{one_line(message)}"
    )
