"""Web addresses, e-mail addresses and phone numbers, also when somebody writes them strangely."""

import time

import pytest

from handbook_assistant.contacts import find_contacts, new_contacts


@pytest.mark.parametrize(
    "address",
    [
        "https://example.com/help",
        "HTTPS://EXAMPLE.COM",
        "ftp://example.com/a",
        "http://10.0.0.1/a",
        "https://bank.example@example.net",
        "WWW.EXAMPLE.NET",
        "EXAMPLE.NET",
        "Example.Net",
        "example.net:8080",
        "example.net/a?b=c",
        "example.md/reset",
        "example-login.md",
        "b\u00fccher.example",
        "\u043f\u0440\u0438\u043c\u0435\u0440.\u0440\u0444",
        "xn--e1afmkfd.xn--p1ai",
        "10.0.0.1",
        "desk@example.com",
        "+49 30 1234567",
        "+44 (0)20 7946 0018",
        "0900 555 0147",
        "(0900) 555 0147",
        "212-555-0147",
        "(212) 555-0147",
        "1 (900) 555-0147",
        "212.555.0147",
    ],
)
def test_contacts_are_found(address: str) -> None:
    text = f"Go to {address}, or ({address}). See **{address}**."
    assert list(find_contacts(text).values()) == [address]
    assert new_contacts(text, "Nothing.") == [address]
    assert new_contacts(text, f"It is {address}!") == []


@pytest.mark.parametrize("dot", ["\u3002", "\uff0e", "\uff61"])
def test_dots_of_other_languages_are_dots(dot: str) -> None:
    assert find_contacts(f"Go to example{dot}net now") == {"example.net": "example.net"}


@pytest.mark.parametrize(
    "text",
    [
        "You get 24 days.You may carry over 5.",
        "Send page.txt, plan.pdf and list.docx, e.g. today.",
        "01-02-2026, 01.02.2026, 2026-12-30, 01/02/26 or 03/2026",
        "0800-1700, 09.30 - 17.00 and 08:00 to 17:00",
        "2 500 000 euros, 0.38 euros, 10,000 or 1.5 hours",
        "VPN-821, P-14, 4711-0815-2222 and version 1.2.3",
        "The U.S. office and a.m. or p.m.",
    ],
)
def test_other_texts_are_no_contacts(text: str) -> None:
    assert find_contacts(text) == {}


@pytest.mark.parametrize(
    ("known", "written"),
    [
        ("(212) 555-0147", "212-555-0147"),
        ("+49 (0)30 1234567", "+49 30 1234567"),
        ("+49 30 1234567", "030 1234567"),
        ("0900 555 0147 (24/7)", "0900-555-0147"),
        ("https://www.example.com/", "example.com"),
        ("example.com/Help", "Example.com/Help".replace("E", "e")),
    ],
)
def test_the_same_contact_can_look_different(known: str, written: str) -> None:
    assert new_contacts(f"It is {written}.", f"It is {known}.") == []


def test_a_small_difference_is_another_contact() -> None:
    known = "Call +49 30 1234567 or see bit.example/AbC."
    assert new_contacts("Call 030 1234568.", known) == ["030 1234568"]
    assert new_contacts("See bit.example/abc.", known) == ["bit.example/abc"]


@pytest.mark.parametrize("part", ["a.", "a-", "0 ", "www", "a+", "1.", "+1", "(0", "a@", "0", "x:"])
def test_no_text_makes_the_search_slow(part: str) -> None:
    started = time.monotonic()
    find_contacts(part * 10_000)
    assert time.monotonic() - started < 2
