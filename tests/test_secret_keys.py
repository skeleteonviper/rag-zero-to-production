"""Secret keys in documents. The examples are put together here, so that no scanner reports us."""

import time

import pytest

from handbook_assistant.secret_keys import has_secret_key


@pytest.mark.parametrize(
    "key",
    [
        "-----BEGIN " + "PRIVATE KEY-----\nMIIE",
        "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
        "AK" + "IA" + "ABCDEFGHIJKLMNOP",
        "AI" + "za" + "a" * 35,
        "gh" + "p_" + "a1" * 18,
        "github" + "_pat_" + "a" * 60,
        "gl" + "pat-" + "a" * 20,
        "xo" + "xb-" + "1" * 24,
        "s" + "k-ant-api03-" + "a" * 40,
        "s" + "k-proj-" + "a1" * 20,
        "s" + "k_live_" + "a" * 24,
    ],
)
def test_keys_are_found(key: str) -> None:
    assert has_secret_key(f"Use this: {key}.")


@pytest.mark.parametrize(
    "text",
    [
        "Passwords must have at least 14 characters.",
        "-----BEGIN PUBLIC KEY-----",
        "Our keys start with sk- and must stay secret.",
        "See task-management-for-the-whole-company-and-its-many-teams.",
        "The page sk-bratislava-office-guidelines-for-new-employees",
        "https://example.com/sk-bratislava-office-rules-for-all-guests-2026",
        "Form P-14, error VPN-821, order 4711-0815-2222-1111-9999-0000",
    ],
)
def test_normal_texts_are_not_keys(text: str) -> None:
    assert not has_secret_key(text)


@pytest.mark.parametrize("part", ["sk-", "sk-a", "s", "-", "xoxb-", "-----BEGIN ", "A"])
def test_no_text_makes_the_search_slow(part: str) -> None:
    started = time.monotonic()
    has_secret_key(part * 50_000)
    assert time.monotonic() - started < 5
