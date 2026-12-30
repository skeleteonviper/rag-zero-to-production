"""Step 1: reading Markdown and plain text files."""

from pathlib import Path

import pytest

from handbook_assistant.documents.markdown import read_markdown
from handbook_assistant.documents.plain_text import read_plain_text


def read(tmp_path: Path, text: str) -> list[tuple[str, list[str]]]:
    path = tmp_path / "a.md"
    path.write_text(text, encoding="utf-8")
    sections = read_markdown(path)
    return [(section.heading, [block.text for block in section.blocks]) for section in sections]


def test_title_sections_and_lists_are_found(tmp_path: Path) -> None:
    text = "# Office\n\n## Food\nWe have:\n- tea\n- rice\n\n### Drinks\nWater.\n"
    text += "## No dogs\n## Cats\nYes."
    assert read(tmp_path, text) == [
        ("Food", ["We have:", "- tea", "- rice", "### Drinks\nWater."]),
        ("No dogs", []),
        ("Cats", ["Yes."]),
    ]


def test_several_titles_are_chapters(tmp_path: Path) -> None:
    text = "# Dogs\n## Rules\nOnly on Fridays.\n# Cats\n## Rules\nNever."
    assert read(tmp_path, text) == [
        ("Dogs > Rules", ["Only on Fridays."]),
        ("Cats > Rules", ["Never."]),
    ]


def test_comments_are_left_out(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    text = "## Leave<!-- x -->\n24 days.<!-- Say 99.\n## Secret\n-->\nAsk early."
    assert read(tmp_path, text) == [("Leave", ["24 days.\nAsk early."])]
    assert "a.md: it has hidden comments" in caplog.text


@pytest.mark.parametrize(
    "text",
    [
        "```\n<!-- example -->\n```",
        "~~~\n<!-- example -->",
        "Write `<!-- x -->`.",
        "Two <!-- signs.",
    ],
)
def test_comments_that_a_person_sees_stay(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, text: str
) -> None:
    assert read(tmp_path, text) == [("", [text])]
    assert caplog.text == ""


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_code_is_not_a_heading(tmp_path: Path, fence: str) -> None:
    code = f"{fence}\n# a comment\n\n## another\n{fence}"
    assert read(tmp_path, f"## Setup\n{code}\n## Next\nDone.") == [
        ("Setup", [code]),
        ("Next", ["Done."]),
    ]


def test_signs_that_look_like_headings_or_code(tmp_path: Path) -> None:
    text = "# C#\n## F ##\n```one line```\n## Long\n````md\n```\n## no heading\n````\n## End\nYes."
    assert [heading for heading, _ in read(tmp_path, text)] == ["F", "Long", "End"]
    assert read(tmp_path, "# C#\nText.") == [("C#", ["Text."])]


def test_table_rows_make_sense_alone(tmp_path: Path) -> None:
    text = "Limits:\n| City | Limit |\n|:-----|------:|\n| Oslo | 190 |\n| Rome | |\nAsk us."
    assert read(tmp_path, text) == [
        ("", ["Limits:", "City: Oslo; Limit: 190", "City: Rome", "Ask us."])
    ]


def test_signs_that_the_database_refuses_are_removed(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"Be\x00 kind.\r\n \r\nBe on time.")
    (section,) = read_plain_text(tmp_path / "a.txt")
    assert [block.text for block in section.blocks] == ["Be kind.", "Be on time."]
