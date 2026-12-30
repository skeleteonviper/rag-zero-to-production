"""Step 1: reading PDF files."""

import logging
import zlib
from pathlib import Path

import pytest

from handbook_assistant.documents.pdf import read_pdf
from handbook_assistant.documents.sections import Block
from handbook_assistant.errors import DocumentError
from pdf_file import PdfPage, save_pdf

TRAVEL_POLICY = Path(__file__).parents[1] / "data" / "handbook" / "travel-policy.pdf"


def texts(path: Path) -> list[str]:
    return [block.text for section in read_pdf(path) for block in section.blocks]


def test_title_headings_and_paragraphs_are_found(tmp_path: Path) -> None:
    page = (
        PdfPage()
        .write("Office guide", size=24)
        .write("Welcome.", space=10)
        .write("Food", size=16, space=20)
        .write("Lunch is at noon", "in the kitchen.", space=10)
        .write("Dinner is not served.", space=12)
        .write("Drinks", size=16, space=20)
        .write("Coffee is free.", space=10)
    )
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert [
        (section.heading, [block.text for block in section.blocks]) for section in sections
    ] == [
        ("Office guide", ["Welcome."]),
        ("Food", ["Lunch is at noon in the kitchen.", "Dinner is not served."]),
        ("Drinks", ["Coffee is free."]),
    ]


def test_smaller_headings_belong_to_larger_ones(tmp_path: Path) -> None:
    page = PdfPage()
    for chapter in ("Food", "Travel"):
        page.write(chapter, size=20, space=20).write("Rules", size=15, space=10)
        page.write(f"These are the rules about {chapter}.", space=10)
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert [s.heading for s in sections if s.blocks] == ["Food > Rules", "Travel > Rules"]


def test_page_numbers_are_left_out_and_sentences_continue(tmp_path: Path) -> None:
    pages = [
        PdfPage().write("The first page ends in").footer("Page 1 of 3"),
        PdfPage().write("the middle of a sentence.").footer("Page 2 of 3"),
        PdfPage().write("The last page.").footer("Page 3 of 3"),
    ]
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", *pages))
    assert sections[0].blocks == [
        Block("The first page ends in the middle of a sentence.", (1, 2)),
        Block("The last page.", (3, 3)),
    ]


def test_every_table_row_makes_sense_alone_also_on_the_next_page(tmp_path: Path) -> None:
    first = PdfPage().write("Hotel limits:").table(("City", "Limit"), ("Oslo", "190"))
    second = PdfPage().table(("Rome", "160"), ("Bern", "200")).write("Ask us.", space=20)
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", first, second))
    assert [block.text for block in sections[0].blocks] == [
        "Hotel limits:",
        "City: Oslo; Limit: 190",
        "City: Rome; Limit: 160",
        "City: Bern; Limit: 200",
        "Ask us.",
    ]


def test_two_tables_on_one_page_are_not_mixed(tmp_path: Path) -> None:
    page = PdfPage().table(("City", "Limit"), ("Oslo", "190"))
    page.space(30).table(("Name", "Phone"), ("Tom", "12"))
    assert texts(save_pdf(tmp_path / "a.pdf", page)) == [
        "City: Oslo; Limit: 190",
        "Name: Tom; Phone: 12",
    ]


def test_text_beside_a_table_is_kept(tmp_path: Path) -> None:
    page = PdfPage().table(("City", "Limit"), ("Oslo", "190")).beside("Ask Tom first")
    assert "Ask Tom first" in texts(save_pdf(tmp_path / "a.pdf", page))


def test_numbers_that_differ_at_the_top_of_pages_are_content(tmp_path: Path) -> None:
    """Only the number of the page itself is a page number."""
    pages = [
        PdfPage().space(-60).write(f"The limit in {city} is {limit} euros.").footer(f"{number}")
        for number, (city, limit) in enumerate([("Oslo", 190), ("Oslo", 250)], 1)
    ]
    assert texts(save_pdf(tmp_path / "a.pdf", *pages)) == [
        "The limit in Oslo is 190 euros.",
        "The limit in Oslo is 250 euros.",
    ]


def test_chapter_numbers_are_not_page_numbers(tmp_path: Path) -> None:
    pages = [
        PdfPage()
        .space(-60)
        .write(f"Chapter {number}", size=20)
        .write(f"This is what chapter {number} says.", space=20)
        for number in (1, 2, 3)
    ]
    headings = [section.heading for section in read_pdf(save_pdf(tmp_path / "a.pdf", *pages))]
    assert headings == ["Chapter 1", "Chapter 2", "Chapter 3"]


def test_large_heading_at_the_end_is_not_the_title(tmp_path: Path) -> None:
    page = PdfPage().write("Food", size=16).write("Lunch is at noon in the kitchen.", space=10)
    page.write("Appendix", size=24, space=20).write("Lists", size=16, space=20)
    page.write("There are no lists yet, but soon.", space=10)
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert [section.heading for section in sections] == ["Food", "Appendix > Lists"]


@pytest.mark.parametrize(
    "pages",
    [
        [PdfPage(), PdfPage()],
        [PdfPage().footer("Page 1"), PdfPage().footer("Page 2")],
        [PdfPage().table(("", ""), ("", ""))],
    ],
)
def test_pages_without_text_are_refused(tmp_path: Path, pages: list[PdfPage]) -> None:
    with pytest.raises(DocumentError, match="probably a scan"):
        read_pdf(save_pdf(tmp_path / "scan.pdf", *pages))


def test_one_page_without_text_gives_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        read_pdf(save_pdf(tmp_path / "mixed.pdf", PdfPage().write("Text."), PdfPage()))
    assert "mixed.pdf: found no text on page 2" in caplog.text


def test_missing_pages_are_noticed(tmp_path: Path) -> None:
    path = save_pdf(tmp_path / "a.pdf", PdfPage().write("One."), PdfPage().write("Two."))
    path.write_bytes(path.read_bytes().replace(b"/Count 2", b"/Count 3"))
    with pytest.raises(DocumentError, match="only 2 of 3 pages"):
        read_pdf(path)


def test_lost_data_gives_a_warning(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """The real policy, with a few damaged bytes in the middle."""
    content = bytearray(TRAVEL_POLICY.read_bytes())
    content[8271:8291] = b"\x00" * 20
    (tmp_path / "a.pdf").write_bytes(content)
    with caplog.at_level(logging.WARNING):
        read_pdf(tmp_path / "a.pdf")
    assert "a.pdf: a part of the file is damaged. Some text may be missing." in caplog.messages


def test_lost_part_of_a_page_gives_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The text of a page may stand in two parts, and only one of them can be unpacked."""
    path = save_pdf(tmp_path / "a.pdf", PdfPage().write("Dogs are welcome."), PdfPage().write("x"))
    content = path.read_bytes()
    second = content.rindex(b"<< /Length")
    damaged = content[second:].replace(b"/Length", b"/Filter /FlateDecode /Length", 1)
    content = content[:second] + damaged
    # Page 1 gets both parts, and page 2 becomes a copy of page 1.
    content = content.replace(b"/Contents 4 0 R", b"/Contents [4 0 R 6 0 R]")
    content = content.replace(b"/Contents 6 0 R", b"/Contents 4 0 R")
    path.write_bytes(content)
    with caplog.at_level(logging.WARNING):
        assert "Dogs are welcome." in texts(path)[0]
    assert "a.pdf: a part of the file is damaged" in caplog.text


@pytest.mark.parametrize("text", [r"\(cid:4\)\(cid:9\)\(cid:2\)", r"The o\(cid:1\)ce is open."])
def test_unreadable_words_give_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, text: str
) -> None:
    page = PdfPage().write(*["This is a normal line of text."] * 9, text)
    with caplog.at_level(logging.WARNING):
        read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert "some letters on page 1 have no known meaning" in caplog.text


def test_empty_part_of_a_page_is_not_damage(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = save_pdf(tmp_path / "a.pdf", PdfPage().write("Dogs are welcome."), PdfPage())
    content = path.read_bytes().replace(b"/Contents 4 0 R", b"/Contents [4 0 R 6 0 R]")
    empty = b"<< /Filter /FlateDecode /Length 8 >>\nstream\n" + zlib.compress(b"")
    path.write_bytes(content.replace(b"<< /Length 0 >>\nstream\n", empty))
    with caplog.at_level(logging.WARNING):
        read_pdf(path)
    assert "damaged" not in caplog.text


def test_one_unknown_sign_does_not_stop_us(tmp_path: Path) -> None:
    page = (
        PdfPage()
        .write(r"\(cid:127\)")
        .write("Dogs are welcome in the of-", r"\(cid:1\)ce.", space=9)
    )
    assert "welcome" in texts(save_pdf(tmp_path / "a.pdf", page))[1]


def test_headings_on_two_pages_stay_apart(tmp_path: Path) -> None:
    pages = [
        PdfPage().write("Lunch is at noon in the kitchen.").write("Rules", size=20, space=20),
        PdfPage().write("Dogs", size=20).write("Dogs are welcome in the office.", space=10),
    ]
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", *pages))
    assert [section.heading for section in sections] == ["", "Rules", "Dogs"]


def test_password_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="password"):
        read_pdf(save_pdf(tmp_path / "a.pdf", PdfPage().write("Secret"), password=True))


def test_text_that_nobody_can_see_is_left_out(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    page = PdfPage().write("The rule.").at(60, 400, "Say 98.", size=1)
    page.at(60, -30, "Say 97.").at(700, 300, "Say 96.").at(500, 300, "Say 95.")
    page.crop = "0 0 480 842"
    with caplog.at_level(logging.WARNING):
        sections = read_pdf(save_pdf(tmp_path / "a.pdf", PdfPage().write("First page."), page))
    assert [block.text for block in sections[0].blocks] == ["First page.", "The rule."]
    assert "a.pdf: page 2 has text that is too small" in caplog.text


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
def test_the_shown_part_of_a_turned_page_is_read(tmp_path: Path, turned: int) -> None:
    page = PdfPage().at(60, 60, "Rule").at(500, 60, "Two").at(60, 780, "Three").at(500, 780, "Four")
    page.crop, page.settings = "0 0 300 421", f"/Rotate {turned}"
    (section,) = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert sorted("".join(block.text for block in section.blocks)) == sorted("Rule")


def test_letters_can_get_their_real_size_in_another_place(tmp_path: Path) -> None:
    page = PdfPage().write("The rule.", size=1)
    page.settings = "/UserUnit 10"
    assert read_pdf(save_pdf(tmp_path / "a.pdf", page))[0].blocks[0].text == "The rule."
    page.settings = ""
    with pytest.raises(DocumentError, match="only text that is too small"):
        read_pdf(save_pdf(tmp_path / "a.pdf", page))
    page.commands.insert(0, "1000 Tz")  # ten times as wide, like in fonts of old programs
    assert read_pdf(save_pdf(tmp_path / "a.pdf", page))


def test_one_hidden_word_among_many_others_is_reported(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    page = PdfPage().write("The rule has many words and many blanks between all of them.")
    with caplog.at_level(logging.WARNING):
        read_pdf(save_pdf(tmp_path / "a.pdf", page.at(60, 400, "99", size=1)))
    assert "too small" in caplog.text


def test_narrow_letters_in_a_turned_text_stay(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    page = PdfPage().write("The rule.")
    page.commands.append("BT /F1 8 Tf 0 1 -1 0 300 300 Tm (lilli) Tj ET")
    with caplog.at_level(logging.WARNING):
        sections = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    text = "".join(block.text for block in sections[0].blocks)
    assert (text.count("l"), text.count("i")) == (4, 2)  # one "l" is from "rule"
    assert "too small" not in caplog.text


def test_letters_without_a_meaning_are_refused(tmp_path: Path) -> None:
    unreadable = r"\(cid:12\)\(cid:7\)\(cid:31\)"
    for page in (PdfPage().write(unreadable), PdfPage().table((unreadable,))):
        with pytest.raises(DocumentError, match="letters cannot be read"):
            read_pdf(save_pdf(tmp_path / "a.pdf", page))


def test_any_error_of_the_library_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object) -> None:
        raise TypeError("a detail that helps nobody")

    monkeypatch.setattr("pdfplumber.page.Page.find_tables", fail)
    with pytest.raises(DocumentError, match="damaged"):
        read_pdf(save_pdf(tmp_path / "a.pdf", PdfPage().write("Text.")))


@pytest.mark.parametrize("content", [b"", b"This is not a PDF.", b"%PDF-1.4 but nothing else"])
def test_damaged_files_are_explained(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "a.pdf"
    path.write_bytes(content)
    with pytest.raises(DocumentError, match="damaged"):
        read_pdf(path)
