"""The log must not contain anything about a person."""

import logging

import pytest

from handbook_assistant.logs import PrivateFormatter, PrivateRequests


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        ("/login/callback?code=secret&state=secret", "/login/callback"),
        ("/api/v1/documents/hr/warning%20anna.pdf?x=1", "/api/v1/documents/..."),
        ("/api/v1/conversations/0b2f", "/api/v1/conversations/..."),
        ("/api/v1/tickets/0b2f/close", "/api/v1/tickets/..."),
        ("/api/v1/leave/0b2f/decision", "/api/v1/leave/..."),
        ("/api/v1/answers/0b2f/rating", "/api/v1/answers/..."),
        ("/api/v1/answers/stream", "/api/v1/answers/stream"),
        ("/api/v1/documents", "/api/v1/documents"),
        ("/api/v1/me/conversations", "/api/v1/me/conversations"),
        ("/documents", "/documents"),
    ],
)
def test_requests_say_nothing_about_a_person(address: str, shown: str) -> None:
    arguments = ("10.1.2.3:1", "GET", address, "1.1", 200)
    line = logging.LogRecord("a", 20, "", 0, '%s - "%s %s HTTP/%s" %d', arguments, None)
    assert PrivateRequests().filter(line)
    assert line.getMessage() == f'- - "GET {shown} HTTP/1.1" 200'


def test_other_lines_stay_as_they_are() -> None:
    line = logging.LogRecord("a", 20, "", 0, "Started server process [%d]", (7,), None)
    assert PrivateRequests().filter(line)
    assert line.getMessage() == "Started server process [7]"


def test_an_unexpected_error_does_not_tell_the_question() -> None:
    question = "Am I pregnant enough for leave?"
    try:
        try:
            int(question)
        except ValueError as error:
            raise RuntimeError(f"Failed for: {question}") from error
    except RuntimeError as error:
        line = logging.LogRecord("a", 40, "", 0, "Unexpected error", (), (type(error), error, None))
        text = PrivateFormatter("%(message)s").format(line)
    assert "pregnant" not in text
    # But it says what happened, and where.
    assert "RuntimeError" in text
    assert "ValueError" in text
    assert "test_logs.py" in text


def test_errors_in_a_circle_end() -> None:
    first, second = ValueError(), KeyError()
    first.__cause__, second.__cause__ = second, first
    text = PrivateFormatter().formatException((ValueError, first, None))
    assert text.count("ValueError") == text.count("KeyError") == 1
