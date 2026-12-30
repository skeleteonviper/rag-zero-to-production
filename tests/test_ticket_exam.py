"""The exam that measures if requests for a ticket are noticed."""

from pathlib import Path

import pytest

from handbook_assistant.errors import EvaluationError
from handbook_assistant.settings import Settings, split_names
from handbook_assistant.ticket_exam import load_ticket_requests
from handbook_assistant.ticket_proposal import propose_ticket
from support import FakeChatModel

OUR_REQUESTS = Path(__file__).parents[1] / "data" / "evaluation" / "ticket_requests.toml"


def test_our_messages_are_valid() -> None:
    requests = load_ticket_requests(OUR_REQUESTS)
    assert sum(request.wants_ticket for request in requests) >= 10
    assert sum(not request.wants_ticket for request in requests) >= 10


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("requests = []", "at least 1 item"),
        ("[[requests]]\nid = 'a'\nmessage = 'b'", "wants_ticket"),
        ("[[requests]]\nid = 'a'\nmessage = 'b'\nwants_ticket = false\nfacts = ['c']", "facts"),
        ("[[requests]]\nid = 'a'\nmessage = 'b'\nwants_ticket = true\n" * 2, "used twice: a"),
    ],
)
def test_refuses_messages_that_could_not_be_measured(
    tmp_path: Path, content: str, message: str
) -> None:
    path = tmp_path / "ticket_requests.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(EvaluationError, match=message):
        load_ticket_requests(path)


def test_every_message_that_wants_a_ticket_reaches_the_model() -> None:
    """The words in the settings decide that. A message without one of them can never succeed."""
    model = FakeChatModel("", {"title": "a", "description": "b"})
    words = split_names(Settings().ticket_words)
    for request in load_ticket_requests(OUR_REQUESTS):
        if request.wants_ticket:
            assert propose_ticket(model, words, request.message, request.earlier), request.id
