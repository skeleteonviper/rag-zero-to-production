"""The last check before a person reads an answer."""

import time

import pytest

from handbook_assistant.answer_check import UNCONFIRMED, Answer, Outcome, check_answer
from handbook_assistant.documents import Chunk
from handbook_assistant.prompt import NOT_FOUND, build_prompt

PIECES = [
    Chunk(
        "travel.pdf > Hotels, page 7",
        "Hotels\nA room may cost 2,500 euros a month. Arrive at 10:00. Leave by 09:30. We "
        "pay 0.38 euros for each kilometre, and 0.05 euros more with a colleague. Cancel three "
        "days before.",
    ),
    Chunk("leave.md > Annual leave", "Annual leave\nYou get 24 days. They expire on 31 March."),
    Chunk("pets.md > Dogs", "Dogs\nDogs may come on Fridays."),
]


def check(text: str, question: str = "What may I do?") -> Answer:
    return check_answer(question, text, PIECES)


def test_only_the_named_sources_are_shown_with_their_numbers() -> None:
    answer = check("You get 24 days [2].")
    assert (answer.text, answer.outcome) == ("You get 24 days [2].", Outcome.ANSWERED)
    assert [(source.number, source.chunk) for source in answer.sources] == [(2, PIECES[1])]
    assert not answer.names_missing_source


@pytest.mark.parametrize(
    "text",
    [
        NOT_FOUND,
        "Sorry, but i could not\nfind that in the handbook!",
        f"{NOT_FOUND} [1]",
        "I could not find that in the handbook [1].",
    ],
)
def test_no_answer_shows_the_closest_pieces(text: str) -> None:
    answer = check(text)
    assert (answer.text, answer.outcome) == (NOT_FOUND, Outcome.NOT_FOUND)
    assert len(answer.sources) == 3


@pytest.mark.parametrize(
    "text",
    [
        f"You get 24 days [2]. {NOT_FOUND}",  # takes itself back
        "You get 24 days [2]. For cats, I could not find that in the handbook.",  # or only a part?
        "You get 24 days.",  # no source
        "You get 24 days [7].",  # no such source
        "You get 24 days [0].",
        "In 2024 [2024], see [a].",  # these are not source numbers
        "The sources do not contain this.",
        "[2].",  # only a source
        "",
    ],
)
def test_a_doubtful_answer_is_not_shown(text: str) -> None:
    answer = check(text)
    assert (answer.text, answer.outcome) == (UNCONFIRMED, Outcome.UNCONFIRMED)
    assert len(answer.sources) == 3
    assert answer.model_text == text  # so that we can find out what happened


@pytest.mark.parametrize(
    ("text", "shown", "numbers"),
    [
        ("Yes [1, 2].", "Yes [1][2].", [1, 2]),
        ("Yes [1; 2].", "Yes [1][2].", [1, 2]),
        ("Yes [1][2].", "Yes [1][2].", [1, 2]),
        ("Yes [1-3].", "Yes [1][2][3].", [1, 2, 3]),
        ("Yes [1\u20132].", "Yes [1][2].", [1, 2]),
        ("Yes [1 and 2].", "Yes [1][2].", [1, 2]),
        ("Yes [1 & 2].", "Yes [1][2].", [1, 2]),
        ("Yes [Source 1, Source 3].", "Yes [1][3].", [1, 3]),
        ("Yes [ 2 ].", "Yes [2].", [2]),
        ("Yes 【2】.", "Yes [2].", [2]),
        ("Yes 【2†source】.", "Yes [2].", [2]),
        (r"Yes \[2\].", "Yes [2].", [2]),
        ("Yes [2, 2].", "Yes [2].", [2]),
        ("Yes [1, and 2].", "Yes [1][2].", [1, 2]),
        ("Yes [Source: 2].", "Yes [2].", [2]),
        ("Yes [0-2].", "Yes [1][2].", [1, 2]),
        ("Yes [2], as in [2024].", "Yes [2], as in [2024].", [2]),  # a year is not a source
        ("[9] Yes [2].", "Yes [2].", [2]),  # no blank is left at the start
        ("- Yes [1]\n- No [2]", "- Yes [1]\n- No [2]", [1, 2]),  # lines stay as they are
    ],
)
def test_ways_to_write_source_numbers(text: str, shown: str, numbers: list[int]) -> None:
    answer = check(text)
    assert answer.text == shown
    assert [source.number for source in answer.sources] == numbers


def test_a_source_that_does_not_exist_is_removed_and_reported() -> None:
    answer = check("Yes [2, 9]. No [9].")
    assert answer.text == "Yes [2]. No."
    assert answer.names_missing_source


@pytest.mark.parametrize(
    ("text", "unknown"),
    [
        ("You get 24 days, until March 31st [2].", []),
        ("You get 42 days or 42 nights [2].", ["42"]),  # reported once
        ("You get 24 days [1].", ["24"]),  # the number is in another source
        ("It costs 2500, 2.500, 2 500 or 2,500.00 euros [1].", []),  # the same number
        ("It costs 500 euros [1].", ["500"]),  # only a part of the number
        ("Arrive at 10 o'clock, or 10:00 [1].", []),
        ("You get 5 cents more [1].", []),
        ("Leave by 9:30 [1].", []),  # the source says 09:30
        ("After day 3 2500 euros are due [1].", []),  # two numbers, not one
        ("Arrive at 10:30 [1].", ["10:30"]),
        ("It costs 1000 euros [1].", ["1000"]),  # not the time 10:00
        ("You get 0,38 euros, or 38 cents [1].", []),
        ("You get 3.8 euros [1].", ["3.8"]),
        ("Cancel 3 days before [1].", []),  # the source says "three"
        ("Cancel 7 days before [1].", ["7"]),  # a page number is not a fact
        ("1. Ask first [2]\n- 2. Then go [2]\n**3.** Rest", []),  # the numbers of a list
        ("Yes, 45 hours are fine [2].", []),  # repeated from the question
        ("Yes [2].", []),  # the source number itself does not count
    ],
)
def test_numbers_from_nowhere_are_reported(text: str, unknown: list[str]) -> None:
    assert check(text, "I worked 45 hours. Is that fine?").unknown_numbers == unknown


@pytest.mark.parametrize(
    "endless", ["\n" * 50_000, "[1†" * 20_000, "[1†" + " " * 50_000, "[1, " * 20_000]
)
def test_endless_text_does_not_block_the_application(endless: str) -> None:
    started = time.monotonic()
    check(f"Yes [2].{endless}x")
    assert time.monotonic() - started < 1


CONTACTS = [
    Chunk("help.md", "Write to desk@example.com or see https://help.example.com/vpn, page 2."),
    Chunk("other.md", "Our shop is shop.example.com."),
]


@pytest.mark.parametrize(
    ("text", "contacts"),
    [
        ("Write to desk@example.com. [1]", ["desk@example.com"]),
        ("See help.example.com/vpn [1].", ["help.example.com/vpn"]),
        ("See https://HELP.example.com/vpn/ [1].", ["https://HELP.example.com/vpn/"]),
        ("Read help.md and page.txt, e.g. 24 days.You may go [1].", []),
        ("Compare it with mine.example.net [1].", ["mine.example.net"]),  # is in the question
    ],
)
def test_contacts_are_named_so_that_a_person_checks_them(text: str, contacts: list[str]) -> None:
    answer = check_answer("Is mine.example.net the same?", text, CONTACTS)
    assert (answer.outcome, answer.contacts) == (Outcome.ANSWERED, contacts)


@pytest.mark.parametrize(
    "text",
    [
        "See https://login.example.net/unlock [1].",
        "Write to desk@example.net [1].",
        "Go to login.example.net [1].",
        "Go to www.login-example [1].",
        "See https://help.example.com/vpn?user=anna [1].",
        "The shop is shop.example.com [1].",  # stands in another source
    ],
)
def test_an_invented_address_is_never_shown(text: str) -> None:
    answer = check_answer("What do I do?", text, CONTACTS)
    assert (answer.text, answer.outcome) == (UNCONFIRMED, Outcome.UNCONFIRMED)


@pytest.mark.parametrize(
    "phone",
    ["+49 30 1234567", "+44 (0)20 7946 0018", "0900 555 0147", "0900-5550147", "212-555-0147"],
)
def test_a_phone_number_is_a_contact_too(phone: str) -> None:
    pieces = [Chunk("a.md", f"Call {phone}.")]
    assert check_answer("Whom?", f"Call {phone} [1].", pieces).contacts == [phone]
    other_form = check_answer("Whom?", f"Call {phone.replace(' ', '-')} [1].", pieces)
    assert other_form.outcome is Outcome.ANSWERED
    invented = phone[:-1] + "9"
    answer = check_answer("Whom?", f"Call {invented} [1].", pieces)
    assert answer.outcome is Outcome.UNCONFIRMED


@pytest.mark.parametrize(
    "text",
    ["01-02-2026", "2026-12-30", "01/02/26", "2 500 000 euros", "0.38 euros", "VPN-821", "24 30 5"],
)
def test_other_numbers_are_no_phone_numbers(text: str) -> None:
    assert check_answer("?", f"It is {text} [1].", [Chunk("a.md", text)]).contacts == []


def test_signs_that_nobody_sees_do_not_reach_the_person() -> None:
    assert check("You get 24\u200b days\U000e0041 [2].").text == "You get 24 days [2]."


def test_the_prompt_teaches_what_the_check_expects() -> None:
    prompt = build_prompt("May dogs come?", PIECES)
    assert NOT_FOUND in prompt
    assert "like [1]" in prompt
    assert "Use only the sources" in prompt
