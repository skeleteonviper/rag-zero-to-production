"""The pages in a real browser, with a real web server and fake models."""

import re
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import (
    Browser,
    Error,
    FilePayload,
    Locator,
    Page,
    Route,
    expect,
    sync_playwright,
)

from api_support import (
    ANNA,
    BEN,
    DANA,
    FakeConversationStore,
    FakeLeaveStore,
    FakeSessionStore,
    FakeTicketStore,
    SlowModel,
    make_service,
    running,
    visit,
    wait_until,
)
from handbook_assistant.api.service import QuestionService
from handbook_assistant.cache import CachedEmbeddingModel
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError, ModelError
from support import FakeChatModel, FakeEmbeddingModel, FakeJobStore, filled_store

OpenPage = Callable[[QuestionService], Page]


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """The browser that is already on this computer, without a window."""
    with sync_playwright() as tool:
        try:
            browser = tool.chromium.launch(channel="chrome")
        except Error:
            browser = tool.chromium.launch(channel="msedge")
        with browser:
            yield browser


@pytest.fixture
def open_page(browser: Browser) -> Iterator[OpenPage]:
    """Open the chat page of a service. At the end, no script may have failed or been refused."""
    mistakes: list[str] = []
    with ExitStack() as until_the_end:

        def open_it(service: QuestionService) -> Page:
            address = until_the_end.enter_context(running(service))
            # Pages of one context share what the browser stores, like tabs of one window.
            context = until_the_end.enter_context(browser.new_context())
            context.add_cookies([{"name": "handbook", "value": "anna", "url": address}])
            page = context.new_page()
            page.on("pageerror", lambda error: mistakes.append(str(error)))
            page.on(
                "console", lambda line: mistakes.append(line.text) if line.type == "error" else None
            )
            page.goto(address)
            return page

        yield open_it
    # The browser itself reports each reply with an error, and here we cause those on purpose.
    assert [line for line in mistakes if "Failed to load resource" not in line] == []


def ask(page: Page, question: str = "When may dogs come?") -> None:
    page.get_by_label("Your question").fill(question)
    page.get_by_label("Your question").press("Enter")


def test_the_page_may_only_load_our_own_files(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    types = {
        "": "text/html",
        "documents": "text/html",
        "login": "text/html",
        "page/documents.js": "text/javascript",
        "page/style.css": "text/css",
    }
    for name, expected in types.items():
        reply = client.get(f"/{name}")
        assert reply.status_code == 200
        assert reply.headers["content-type"].startswith(expected)
        assert "default-src 'none'" in reply.headers["content-security-policy"]
        assert reply.headers["cache-control"] == "no-cache"
    # Nothing outside the folder can be read.
    assert client.get("/page/%2e%2e/service.py").status_code == 404


@pytest.mark.browser
def test_pages_come_first_and_then_the_answer(chunks: list[Chunk], open_page: OpenPage) -> None:
    model = SlowModel()
    page = open_page(make_service(chunks, model))
    ask(page)
    expect(page.get_by_role("heading", name="Closest pages")).to_be_visible()
    expect(page.get_by_text("Writing the answer…")).to_be_visible()
    expect(page.get_by_role("button", name="Send")).to_be_hidden()

    model.may_finish.set()
    expect(page.locator(".answer")).to_contain_text("On Fridays")
    expect(page.get_by_text("Writing the answer…")).to_be_hidden()
    expect(page.locator("details")).to_have_count(1)  # only the page that the answer uses
    expect(page.get_by_role("button", name="Send")).to_be_visible()

    # The number in the answer opens its page.
    expect(page.get_by_text("Dogs may come")).to_be_hidden()
    page.get_by_role("button", name="Open page 1").click()
    expect(page.get_by_text("Dogs may come")).to_be_visible()


@pytest.mark.browser
def test_the_answer_does_not_disturb_a_person_who_reads(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    model = SlowModel()
    page = open_page(make_service(chunks, model, answer_cache_minutes=0))
    ask(page)
    pets = page.locator("summary", has_text="Pets")
    pets.press("Enter")  # open a page with the keyboard, while the model writes
    model.may_finish.set()
    expect(page.locator(".answer")).to_be_visible()
    expect(pets).to_be_focused()
    expect(page.get_by_text("Dogs may come")).to_be_visible()

    # A person who scrolls back to an older answer stays there when the next one arrives.
    model.may_finish.clear()
    page.set_viewport_size({"width": 500, "height": 300})
    ask(page)
    expect(page.get_by_text("Writing the answer…")).to_be_visible()
    pets.last.press("Enter")
    page.evaluate("window.scrollTo(0, 0)")
    model.may_finish.set()
    expect(page.locator(".answer")).to_have_count(2)
    expect(pets.last).to_be_focused()
    assert page.evaluate("window.scrollY") == 0


@pytest.mark.browser
@pytest.mark.parametrize(("width", "height"), [(1280, 720), (375, 667), (320, 490)])
def test_the_form_never_covers_what_is_selected(
    chunks: list[Chunk], open_page: OpenPage, width: int, height: int
) -> None:
    page = open_page(make_service(chunks))
    page.set_viewport_size({"width": width, "height": height})
    for number in range(1, 7):  # enough answers to fill more than one window
        ask(page)
        expect(page.locator(".answer")).to_have_count(number)
    selected = page.locator(":focus")
    for _ in range(12):  # each answer has a number and a page to select
        page.keyboard.press("Shift+Tab")
        # Ask the browser what is really on top in the middle of the selected thing.
        assert selected.evaluate("""it => {
            const { x, y, width, height } = it.getBoundingClientRect();
            return it.contains(document.elementFromPoint(x + width / 2, y + height / 2));
        }""")


@pytest.mark.browser
def test_a_conversation_is_kept_until_it_is_deleted(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks, "On Fridays [1]"))
    ask(page)
    expect(page.locator(".answer")).to_have_count(1)
    expect(page.get_by_text("Understood as")).to_have_count(0)  # the first question is complete
    ask(page, "And in August?")
    expect(page.locator(".answer")).to_have_count(2)
    # The fake model gives the same text for everything, also for the completed question.
    expect(page.get_by_text("Understood as: On Fridays [1]")).to_be_visible()

    before = page.locator("#conversation").inner_text()
    page.reload()
    expect(page.locator(".answer")).to_have_count(2)
    assert page.locator("#conversation").inner_text() == before
    expect(page.get_by_text("Ask anything about our rules")).to_be_hidden()

    page.once("dialog", lambda question: question.dismiss())
    page.get_by_role("button", name="Delete conversation").click()
    expect(page.locator(".answer")).to_have_count(2)  # the person said no
    page.once("dialog", lambda question: question.accept())
    page.get_by_role("button", name="Delete conversation").click()
    expect(page.locator(".answer")).to_have_count(0)
    page.reload()
    expect(page.get_by_text("Ask anything about our rules")).to_be_visible()


@pytest.mark.browser
def test_a_conversation_that_was_deleted_elsewhere(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    service = make_service(chunks)
    page = open_page(service)
    ask(page)
    expect(page.locator(".answer")).to_have_count(1)
    with service.conversations() as store:
        assert isinstance(store, FakeConversationStore)
        store.conversations.clear()
    ask(page, "And in August?")
    expect(page.locator(".reply > .warning", has_text="does not exist any more")).to_be_visible()
    page.get_by_role("button", name="Ask again").click()  # in a new conversation
    expect(page.locator(".answer")).to_have_count(2)


@pytest.mark.browser
def test_two_tabs_do_not_lose_a_conversation(chunks: list[Chunk], open_page: OpenPage) -> None:
    service = make_service(chunks)
    first = open_page(service)
    second = first.context.new_page()
    second.goto(first.url)

    ask(first)
    expect(first.locator(".answer")).to_have_count(1)
    ask(second)  # joins the conversation of the first tab
    expect(second.locator(".answer")).to_have_count(1)
    first.reload()
    expect(first.locator(".answer")).to_have_count(2)

    # The first tab deletes it and starts a new one. The second tab still knows the old one.
    first.once("dialog", lambda question: question.accept())
    first.get_by_role("button", name="Delete conversation").click()
    expect(first.locator(".answer")).to_have_count(0)
    ask(first)
    expect(first.locator(".answer")).to_have_count(1)
    ask(second)
    expect(second.locator(".reply > .warning")).to_be_visible()
    first.reload()
    expect(first.locator(".answer")).to_have_count(1)
    with service.conversations() as store:
        assert isinstance(store, FakeConversationStore)
        assert len(store.conversations) == 1


@pytest.mark.browser
def test_a_refused_question_does_not_lose_the_conversation(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks))
    ask(page)
    expect(page.locator(".answer")).to_have_count(1)
    page.locator("#question").evaluate("field => field.removeAttribute('maxlength')")
    ask(page, "a" * 1001)
    expect(page.locator(".reply > .warning")).to_be_visible()
    page.reload()
    expect(page.locator(".answer")).to_have_count(1)


@pytest.mark.browser
def test_stop_ends_the_waiting(chunks: list[Chunk], open_page: OpenPage) -> None:
    model = SlowModel()
    service = make_service(chunks, model)
    page = open_page(service)
    ask(page)
    expect(page.get_by_role("heading", name="Closest pages")).to_be_visible()
    page.get_by_role("button", name="Stop").click()
    expect(page.get_by_text("Stopped.")).to_be_visible()
    expect(page.locator("details")).to_have_count(3)  # the pages stay
    model.may_finish.set()

    # The server cannot know if a person stopped or lost the connection, so it keeps the answer.
    def is_kept() -> bool:
        with service.conversations() as store:
            assert isinstance(store, FakeConversationStore)
            (exchanges,) = store.conversations.values()
            return len(exchanges) == 1

    wait_until(is_kept)
    page.get_by_role("button", name="Ask again").click()
    expect(page.locator(".answer")).to_contain_text("On Fridays")
    page.reload()
    expect(page.locator(".answer")).to_have_count(2)


@pytest.mark.browser
def test_problems_and_warnings_are_shown(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks, DatabaseError("private")))
    ask(page)
    expect(page.locator(".reply > .warning")).to_contain_text("cannot be used right now")
    expect(page.get_by_text("private")).to_have_count(0)

    busy = make_service(chunks, questions_at_once=1)
    page = open_page(busy)
    with busy.place(BEN):
        ask(page)
        expect(page.locator(".reply > .warning")).to_contain_text("try again")

    page = open_page(make_service(chunks, questions_per_person_per_hour=1))
    ask(page)
    page.locator(".answer").wait_for()
    ask(page)
    expect(page.locator(".reply > .warning")).to_contain_text("You can try again in 12 minutes.")

    page = open_page(make_service(chunks, "On 99 days [1][9]"))
    ask(page)
    expect(page.locator(".reply > .warning")).to_contain_text(["99", "a page that we do not have"])


@pytest.mark.browser
def test_a_lost_connection_is_explained(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks))
    page.route("**/stream", lambda route: route.fulfill(body="event: pages\ndata: []\n\n"))
    ask(page)
    expect(page.locator(".reply > .warning")).to_have_text(
        "The connection was lost. Please ask again."
    )
    page.unroute("**/stream")
    page.route("**/stream", lambda route: route.abort())
    ask(page)
    expect(page.locator(".reply > .warning").last).to_contain_text("cannot be reached")


@pytest.mark.browser
def test_nothing_in_a_document_or_an_answer_can_run(open_page: OpenPage) -> None:
    attack = "<img src=x onerror=\"document.title='broken'\"><b>dogs</b>"
    documents = [Chunk(source=attack, text=attack)]
    page = open_page(make_service(documents, f"{attack} [1]"))
    ask(page, attack)
    expect(page.locator(".answer")).to_contain_text("<b>dogs</b>")
    expect(page.locator("main img, main b")).to_have_count(0)
    expect(page).to_have_title("Handbook assistant")


@pytest.mark.browser
def test_an_address_in_an_answer_needs_a_look(open_page: OpenPage) -> None:
    address = "https://dogs.example.com/list"
    page = open_page(make_service([Chunk("dogs.md", f"Dogs: {address}")], f"See {address} [1]"))
    ask(page)
    expect(page.locator(".reply > .warning")).to_contain_text(
        f"Check this contact before you use it, and never send your password to anybody: {address}"
    )
    expect(page.locator("main a")).to_have_count(0)  # one careless click is not enough


@pytest.mark.browser
@pytest.mark.parametrize("colours", ["light", "dark"])
def test_everybody_can_use_it(chunks: list[Chunk], open_page: OpenPage, colours: str) -> None:
    page = open_page(make_service(chunks, "On 99 days [1]"))
    page.emulate_media(color_scheme="dark" if colours == "dark" else "light")
    page.set_viewport_size({"width": 320, "height": 640})  # a small phone
    check_for_everybody(page)

    page.get_by_role("button", name="Can I bring my dog").click()
    page.locator(".answer").wait_for()
    page.locator("summary").click()
    check_for_everybody(page)
    page.get_by_role("button", name="No, this did not help").click()
    check_for_everybody(page)


def check_for_everybody(page: Page) -> None:
    """Look for what a person with a disability could not use, and for text beside the screen."""
    rules = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
    result = Axe().run(page, options={"runOnly": rules})
    assert result.violations_count == 0, result.generate_report()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


# --- The page with the documents ---


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "handbook"
    folder.mkdir()
    return folder


def choose(page: Page, *files: tuple[str, bytes]) -> None:
    payloads: list[FilePayload] = [
        {"name": name, "mimeType": "text/plain", "buffer": content} for name, content in files
    ]
    expect(page.get_by_label("Choose files")).to_be_enabled()
    page.get_by_label("Choose files").set_input_files(payloads)


def row(page: Page, name: str) -> Locator:
    return page.get_by_role("listitem").filter(has=page.get_by_role("button", name=name))


@pytest.mark.browser
def test_upload_follow_and_delete(chunks: list[Chunk], open_page: OpenPage, folder: Path) -> None:
    jobs = FakeJobStore()
    store = filled_store(chunks)
    page = open_page(make_service(chunks, jobs=jobs, store=store, handbook_folder=folder))
    page.get_by_role("link", name="Documents").click()
    expect(row(page, "Delete a.md")).to_contain_text("Ready")

    page.get_by_label("Choose files").focus()
    choose(page, ("new #1?.txt", b"x"), ("a.md", b"New"), ("empty.txt", b""), ("b #2.txt", b"y"))
    expect(page.get_by_text("2 of 4 received.")).to_be_visible()
    expect(page.locator("#problems li")).to_contain_text(["signs that we cannot use", "is empty"])
    assert (folder / "b #2.txt").read_bytes() == b"y"
    expect(row(page, "Delete a.md")).to_contain_text("answers use the old version")
    expect(page.get_by_label("Choose files")).to_be_focused()  # ready for the next one
    check_for_everybody(page)

    # The page follows the work without a click, and does not disturb a keyboard user.
    page.get_by_role("button", name="Delete a.md").focus()
    jobs.take()
    jobs.show_progress("a.md", 16, 40)
    expect(row(page, "Delete a.md")).to_contain_text("Preparing: 16 of 40 pieces")
    expect(page.get_by_role("progressbar", name="Progress of a.md")).to_be_visible()
    expect(page.get_by_role("button", name="Delete a.md")).to_be_focused()
    check_for_everybody(page)
    jobs.fail("a.md", "It is damaged.")
    expect(row(page, "Delete a.md")).to_contain_text(
        "Not replaced. It is damaged. Answers still use the old version."
    )
    check_for_everybody(page)

    news = page.locator("#news")  # a screen reader reads it out
    expect(news).to_contain_text("a.md: Not replaced.")
    choose(page, ("a.md", b"Newer"))
    expect(news).to_be_empty()

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete b #2.txt").click()
    expect(row(page, "Delete b #2.txt")).to_contain_text("Waiting to be deleted")
    expect(page.get_by_text("Answers no longer use b #2.txt.")).to_be_visible()
    assert not (folder / "b #2.txt").exists()
    page.get_by_role("button", name="Delete b #2.txt").focus()
    jobs.take()
    jobs.finish("b #2.txt")
    expect(row(page, "Delete b #2.txt")).to_have_count(0)
    expect(page.get_by_role("heading", name="Documents that you may read")).to_be_focused()


@pytest.mark.browser
def test_an_editor_must_choose_who_can_read_a_new_document(
    chunks: list[Chunk], open_page: OpenPage, folder: Path
) -> None:
    (folder / "managers").mkdir()
    store = filled_store(chunks)
    store.set_rules({".": ("everyone",), "managers": ("managers",)})
    jobs = FakeJobStore()
    jobs.add("a.md", is_removal=False)  # while there is work, the page looks every two seconds
    page = open_page(make_service(chunks, store=store, jobs=jobs, handbook_folder=folder))
    page.goto(f"{page.url}documents")
    select = page.get_by_label("Folder")
    expect(select).to_contain_text("can be read by: managers")
    expect(select).to_have_value("")
    expect(page.get_by_label("Choose files")).to_be_disabled()
    check_for_everybody(page)

    select.select_option("managers")
    choose(page, ("bands.txt", b"x"))
    expect(page.get_by_text("1 of 1 received.")).to_be_visible()
    assert (folder / "managers" / "bands.txt").read_bytes() == b"x"
    expect(row(page, "Delete managers/bands.txt")).to_contain_text("Waiting")
    expect(select).to_have_value("managers")  # the list came again, and the choice is still there

    # Somebody closes the folder. Only one is left, but it is open for everyone. So the page must
    # not choose it.
    store.set_rules({".": ("everyone",), "managers": ("others",)})
    expect(page.get_by_text("The folder that you chose has changed.")).to_be_visible()
    for _ in range(2):  # also not when the list comes again
        expect(select).to_have_value("")
        expect(select).to_contain_text("Main folder")
        expect(page.get_by_label("Choose files")).to_be_disabled()
        with page.expect_response("**/api/v1/documents"):
            pass
    expect(row(page, "Delete managers/bands.txt")).to_have_count(0)
    select.select_option(".")
    expect(page.get_by_label("Choose files")).to_be_enabled()

    # Now other people can read it. That may change what the person wants.
    store.set_rules({".": ("managers",)})
    expect(select).to_have_value("")
    store.set_rules({"managers": ("others",), "new": ("managers",)})  # it does not exist yet
    expect(page.get_by_text("There is no folder where you can add documents.")).to_be_visible()


@pytest.mark.browser
def test_documents_page_says_when_the_server_is_gone(
    chunks: list[Chunk], open_page: OpenPage, folder: Path
) -> None:
    page = open_page(make_service(chunks, handbook_folder=folder))
    page.goto(f"{page.url}documents")
    expect(row(page, "Delete a.md")).to_be_visible()
    page.route("**/api/**", lambda route: route.abort())
    choose(page, ("new.txt", b"x"))
    problems = page.get_by_role("alert")  # a screen reader reads it out
    expect(problems).to_contain_text("new.txt: The assistant cannot be reached.")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete a.md").click()
    expect(problems).to_contain_text("a.md: The assistant cannot be reached.")
    page.reload()
    expect(page.get_by_text("The list cannot be loaded.")).to_be_visible()
    expect(page.get_by_label("Choose files")).to_be_disabled()


@pytest.mark.browser
def test_documents_page_tells_the_truth_about_open_work(
    chunks: list[Chunk], open_page: OpenPage, folder: Path
) -> None:
    jobs = FakeJobStore()
    jobs.worker_running = False
    jobs.add("a.md", is_removal=True)
    page = open_page(make_service(chunks, jobs=jobs, handbook_folder=folder, upload_megabytes=1))
    page.goto(f"{page.url}documents")
    text = row(page, "Delete a.md")
    expect(text).to_contain_text("Waiting to be deleted. Answers still use it.")
    expect(page.get_by_text("is not running, so the work has to wait")).to_be_visible()
    jobs.worker_running = True
    jobs.take()
    jobs.try_again("a.md", 60, "This did not work yet.")
    expect(text).to_contain_text("Waiting to be deleted. This did not work yet. Answers still")
    expect(page.get_by_text("is not running")).to_have_count(0)
    jobs.pauses.clear()
    jobs.take()
    expect(text).to_contain_text("Being deleted. Answers still use it.")
    jobs.fail("a.md", "Ask us.")
    expect(text).to_contain_text("Not deleted. Ask us. Answers still use it.")

    # The page refuses this one without sending it.
    choose(page, ("large.txt", b"x" * 1_000_001))
    expect(page.get_by_role("alert")).to_contain_text("too large. The limit is 1 MB.")


@pytest.mark.browser
def test_documents_page_leaves_a_busy_person_alone(
    chunks: list[Chunk], open_page: OpenPage, folder: Path
) -> None:
    jobs = FakeJobStore()
    for name in ("0.md", "z.md"):
        jobs.add(name, is_removal=False)
    page = open_page(make_service(chunks, jobs=jobs, handbook_folder=folder))
    page.goto(f"{page.url}documents")
    # Something above disappears while the keyboard is on the last button.
    page.get_by_role("button", name="Delete z.md").focus()
    jobs.take()
    jobs.finish("0.md")
    expect(row(page, "Delete 0.md")).to_have_count(0)
    expect(page.get_by_text("0.md is no longer in the list.")).to_be_visible()
    expect(page.get_by_role("button", name="Delete z.md")).to_be_focused()

    # An upload takes long. In the meantime, the person deletes something and moves on.
    asks_to_stay = "!dispatchEvent(new Event('beforeunload', { cancelable: true }))"
    held: list[Route] = []
    page.route("**/documents/new.txt", held.append)
    choose(page, ("empty.txt", b""), ("new.txt", b"x"))
    expect(page.get_by_text("Sending 2 of 2: new.txt. Please keep this page open.")).to_be_visible()
    assert page.evaluate(asks_to_stay)
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete z.md").click()
    expect(page.get_by_text("Answers no longer use z.md.")).to_be_visible()
    page.get_by_role("button", name="Delete a.md").focus()
    held[0].continue_()
    expect(page.get_by_text("1 of 2 received.")).to_be_visible()
    expect(page.get_by_role("alert")).to_contain_text("empty.txt: This document is empty.")
    expect(page.get_by_role("button", name="Delete a.md")).to_be_focused()
    assert not page.evaluate(asks_to_stay)


@pytest.mark.browser
def test_a_reader_sees_the_documents_only(
    chunks: list[Chunk], open_page: OpenPage, folder: Path
) -> None:
    page = open_page(make_service(chunks, handbook_folder=folder))
    cookie = page.context.cookies()[0]
    page.context.add_cookies([{**cookie, "value": "ben"}])  # type: ignore[typeddict-item]
    page.goto(f"{page.url}documents")
    expect(page.get_by_text("Ben Costa")).to_be_visible()
    expect(page.get_by_text("a.md", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Delete a.md")).to_have_count(0)
    expect(page.locator("#editing")).to_be_hidden()


# --- The login ---


@pytest.mark.browser
@pytest.mark.database
def test_a_real_login(chunks: list[Chunk], browser: Browser) -> None:
    """With the login service of compose.yaml, which only knows certain addresses of ours."""
    service = make_service(chunks)
    with running(service, "localhost", 8002) as address, browser.new_context() as context:
        page = context.new_page()
        page.goto(f"{address}/documents")
        expect(page.get_by_role("heading", name="Handbook assistant")).to_be_visible()
        page.get_by_role("link", name="Sign in").click()

        # This is the page of the login service, not ours.
        page.get_by_label("Email Address").fill("anna@example.com")
        page.get_by_label("Password").fill("try-the-handbook")
        page.get_by_role("button", name="Login").click()

        page.wait_for_url(f"{address}/documents")  # the page that we wanted to see at first
        expect(page.get_by_text("Anna Berg")).to_be_visible()
        expect(page.locator("#editing")).to_be_visible()  # Anna is in the group of the editors
        assert page.evaluate("document.cookie") == ""  # no script can read our cookies

        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_text("You are signed out.")).to_be_visible()
        page.go_back()
        expect(page.get_by_role("link", name="Sign in")).to_be_visible()


def use_as(page: Page, session: str | None) -> None:
    """From now on, somebody else is signed in with this browser, or nobody."""
    page.context.clear_cookies()
    if session:
        page.context.add_cookies([{"name": "handbook", "value": session, "url": page.url}])


@pytest.mark.browser
def test_a_session_that_ends_does_not_lose_the_question(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks))
    address = page.url
    expect(page.get_by_text("Anna Berg")).to_be_visible()
    use_as(page, None)
    ask(page, "May dogs come?")
    expect(page.get_by_text("You are not signed in any more.")).to_be_visible()
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # looks at it again
    page.wait_for_url("**/login?page=%2F")

    page.context.add_cookies([{"name": "handbook", "value": "anna", "url": address}])
    page.goto(address)  # in the same tab, after signing in again
    expect(page.get_by_label("Your question")).to_have_value("May dogs come?")
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".answer")).to_have_text("On Fridays 1")


@pytest.mark.browser
def test_two_people_share_a_browser(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks))
    ask(page, "The question of Anna?")
    expect(page.locator(".answer")).to_be_visible()
    page.get_by_label("Your question").fill("Not sent yet")

    # Ben signs in at another tab, and then finds the old one.
    use_as(page, "ben")
    page.evaluate("dispatchEvent(new Event('focus'))")
    expect(page.get_by_text("Ben Costa")).to_be_visible()
    expect(page.locator(".question")).to_have_count(0)
    expect(page.get_by_label("Your question")).to_have_value("")
    ask(page, "The question of Ben?")
    expect(page.locator(".answer")).to_be_visible()

    # Anna's conversation is still there for her. A page from the memory of the browser is loaded
    # again. The browser of our tests has no such memory, so we only send the event.
    use_as(page, "anna")
    page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    expect(page.get_by_text("Anna Berg")).to_be_visible()
    expect(page.locator(".question")).to_have_text(["The question of Anna?"])

    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_text("You are signed out.")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize("message", ["ended", "failed", "blocked", "later", "constructor", ""])
def test_login_page_for_everybody(chunks: list[Chunk], open_page: OpenPage, message: str) -> None:
    page = open_page(make_service(chunks))
    page.set_viewport_size({"width": 320, "height": 490})
    page.goto(f"{page.url}login?message={message}&page=/documents")
    link = page.get_by_role("link", name="Sign in")
    expect(link).to_have_attribute("href", "/login/start?page=%2Fdocuments")
    # Only our own messages are shown.
    is_ours = message not in ("constructor", "")
    assert bool(page.locator("#notice").inner_text()) is is_ours
    check_for_everybody(page)


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_documents_page_on_a_small_phone(
    chunks: list[Chunk], open_page: OpenPage, folder: Path, scheme: Literal["light", "dark"]
) -> None:
    jobs = FakeJobStore()
    jobs.add("a-very-long-name-" * 9 + ".txt", is_removal=False)
    sessions = FakeSessionStore()
    sessions.sessions["anna"] = replace(ANNA, name="somebody.with.a.very.long.address@example.com")
    store = filled_store(chunks)
    store.set_rules(
        {".": ("everyone", *(f"a-group-with-a-long-name-{number}" for number in range(5)))}
    )
    service = make_service(
        chunks, store=store, jobs=jobs, sessions=sessions, handbook_folder=folder
    )
    page = open_page(service)
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": 320, "height": 490})
    page.goto(f"{page.url}documents")
    expect(page.get_by_text("Waiting.")).to_be_visible()
    choose(page, (f"{'handbook_' * 10}.txt", b""))
    expect(page.get_by_role("alert")).to_contain_text("is empty")
    check_for_everybody(page)


# --- The page with a person's own data ---


@pytest.mark.browser
def test_people_see_download_and_delete_their_data(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks))
    ask(page, "May dogs come?")
    expect(page.locator(".answer")).to_be_visible()
    page.get_by_role("link", name="Your data").click()
    expect(page.get_by_text("Your conversations: 1 now.")).to_be_visible()
    expect(page.get_by_text("deleted 90 days after its last question")).to_be_visible()
    expect(page.get_by_text("only read by models on the same computer")).to_be_visible()

    with page.expect_download() as waiting:
        page.get_by_role("button", name="Download my data").click()
    assert waiting.value.suggested_filename == "my-handbook-data.json"
    assert "May dogs come?" in waiting.value.path().read_text(encoding="utf-8")

    button = page.get_by_role("button", name="Delete all my conversations")
    page.once("dialog", lambda dialog: dialog.dismiss())
    button.click()
    expect(page.get_by_text("Your conversations: 1 now.")).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    button.click()
    expect(page.get_by_text("All your conversations are deleted.")).to_be_visible()
    expect(page.get_by_text("Your conversations: 0 now.")).to_be_visible()
    expect(button).to_be_disabled()

    # The chat page finds out by itself that its conversation is gone.
    page.get_by_role("link", name="Back to the questions").click()
    expect(page.locator("#examples")).to_be_visible()
    expect(page.locator(".question")).to_have_count(0)


@pytest.mark.browser
def test_a_failed_download_is_a_message_and_not_a_file(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks))
    page.goto(f"{page.url}privacy")
    problem = {"title": "Too Many Requests", "status": 429, "detail": "Enough for today."}
    page.route("**/api/v1/me/data", lambda route: route.fulfill(status=429, json=problem))
    page.get_by_role("button", name="Download my data").click()
    expect(page.get_by_text("Enough for today.")).to_be_visible()
    expect(page.get_by_role("button", name="Download my data")).to_be_enabled()


@pytest.mark.browser
def test_the_page_names_an_outside_model(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks))
    kept = {
        "conversations": 0,
        "conversation_days": 1,
        "account_days": 365,
        "record_days": 365,
        "ticket_days": None,
        "leave_days": None,
        "backup_days": 31,
        "answer_minutes": 60,
        "sent_to": ["api.openai.com"],
    }
    page.route("**/api/v1/me/privacy", lambda route: route.fulfill(json=kept))
    page.goto(f"{page.url}privacy")
    expect(page.get_by_text("your question is sent to: api.openai.com.")).to_be_visible()
    expect(page.get_by_text("deleted one day after its last question")).to_be_visible()
    expect(page.get_by_text("normally leaves them after 31 days")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_page_with_personal_data_on_a_small_phone(
    chunks: list[Chunk], open_page: OpenPage, scheme: Literal["light", "dark"]
) -> None:
    page = open_page(make_service(chunks))
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": 320, "height": 490})
    page.goto(f"{page.url}privacy")
    expect(page.locator("#things li")).to_have_count(7)
    expect(page.locator("#things")).to_contain_text(
        "After at most 60 minutes, they are no longer used"
    )
    check_for_everybody(page)


# --- Tickets for the IT desk ---

WRITTEN = {"title": "Broken mouse", "description": "The mouse does not move."}


@pytest.mark.browser
def test_a_prepared_ticket_waits_for_the_person(chunks: list[Chunk], open_page: OpenPage) -> None:
    tickets = FakeTicketStore()
    page = open_page(make_service(chunks, FakeChatModel("", WRITTEN), tickets=tickets))
    ask(page, "My mouse does not move. Please open a ticket.")
    expect(page.locator(".answer")).to_contain_text("Nothing is sent until you create it.")
    expect(page.get_by_label("Title")).to_have_value("Broken mouse")
    expect(page.get_by_role("heading", name="Closest pages")).to_be_visible()

    # Somebody who does not want it finds a button to change their mind.
    page.get_by_role("button", name="Do not create it").click()
    expect(page.get_by_label("Title")).to_have_count(0)
    page.get_by_role("button", name="Write to the IT desk").press("Enter")
    expect(page.get_by_label("Title")).to_be_focused()
    page.reload()  # still nothing is sent
    expect(page.get_by_label("Title")).to_have_value("Broken mouse")
    assert tickets.tickets == []

    page.get_by_label("What should the IT desk know?").fill("The mouse of room 14.")
    page.get_by_role("button", name="Create the ticket").click()
    done = page.get_by_text("Ticket 1 is with the IT desk.")
    expect(done).to_be_focused()
    ((owner, ticket),) = tickets.tickets
    assert (owner, ticket.title) == (ANNA.id, "Broken mouse")
    assert ticket.description == "The mouse of room 14."
    page.reload()  # it does not ask again
    expect(done).to_be_visible()
    expect(page.get_by_label("Title")).to_have_count(0)
    tickets.close(ticket.id, DANA.id)
    page.reload()
    expect(page.get_by_text("Ticket 1 is done.")).to_be_visible()

    # If only the tickets cannot be read, the conversation is still there.
    page.route(re.compile("/api/v1/tickets"), lambda route: route.abort())
    page.reload()
    expect(page.locator(".answer")).to_be_visible()
    expect(page.get_by_text("We cannot see what you have already sent.")).to_be_visible()


@pytest.mark.browser
def test_a_changed_text_is_not_lost_when_the_first_one_has_arrived(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    tickets = FakeTicketStore()
    page = open_page(make_service(chunks, FakeChatModel("", WRITTEN), tickets=tickets))
    ask(page, "My mouse does not move. Please open a ticket.")
    send = page.get_by_role("button", name="Create the ticket")

    def lose_the_reply(route: Route) -> None:
        # In this moment, nobody can change or cancel it.
        expect(page.get_by_role("button", name="Do not create it")).to_be_disabled()
        route.fetch()
        route.abort()

    page.route("**/api/v1/tickets/*", lose_the_reply, times=1)
    send.click()
    expect(page.get_by_text("The assistant cannot be reached.")).to_be_visible()
    expect(send).to_be_focused()
    page.get_by_label("Title").fill("Broken mouse in room 14")
    page.reload()  # now the page finds out that the first text has arrived
    expect(page.get_by_text("Ticket 1 is with the IT desk.")).to_be_visible()
    expect(page.get_by_label("Title")).to_have_value("Broken mouse in room 14")
    assert [ticket.title for _, ticket in tickets.tickets] == ["Broken mouse"]
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete conversation").click()
    expect(page.get_by_label("Title")).to_have_count(0)
    assert "room 14" not in page.evaluate("JSON.stringify(sessionStorage)")


@pytest.mark.browser
def test_the_same_words_can_mean_another_ticket(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks, FakeChatModel("", WRITTEN)))
    for title in ("My keyboard", "My screen"):
        ask(page, "Please open a ticket for it.")
        form = page.locator(".confirm").last
        expect(form.get_by_label("Title")).to_have_value("Broken mouse")
        form.get_by_label("Title").fill(title)
    page.reload()
    titles = page.get_by_label("Title")
    expect(titles.first).to_have_value("My keyboard")
    expect(titles.last).to_have_value("My screen")
    page.goto(f"{page.url}tickets")
    page.get_by_label("Title").fill("Not from the chat")
    page.goto(page.url.replace("tickets", "privacy"))
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete all my conversations").click()
    expect(page.get_by_text("All your conversations are deleted.")).to_be_visible()
    kept = page.evaluate("JSON.stringify(sessionStorage)")
    assert ("My screen" in kept, "Not from the chat" in kept) == (False, True)


@pytest.mark.browser
def test_a_second_text_becomes_a_second_ticket(chunks: list[Chunk], open_page: OpenPage) -> None:
    tickets = FakeTicketStore()
    page = open_page(make_service(chunks, FakeChatModel("", WRITTEN), tickets=tickets))
    ask(page, "My mouse does not move. Please open a ticket.")
    expect(page.get_by_label("Title")).to_be_visible()
    other = page.context.new_page()  # the same conversation in a second tab
    other.goto(page.url)
    other.get_by_role("button", name="Create the ticket").click()
    expect(other.get_by_text("Ticket 1 is with the IT desk.")).to_be_visible()

    page.get_by_label("Title").fill("Broken mouse in room 14")
    page.get_by_role("button", name="Create the ticket").click()
    expect(page.get_by_text("with the text before your last change")).to_be_visible()
    page.get_by_role("button", name="Create the ticket").click()
    expect(page.get_by_text("Ticket 2 is with the IT desk.")).to_be_visible()
    titles = [ticket.title for _, ticket in tickets.tickets]
    assert titles == ["Broken mouse", "Broken mouse in room 14"]


@pytest.mark.browser
def test_a_long_text_survives_the_end_of_the_session(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks))
    address = f"{page.url}tickets"
    page.goto(address)
    page.get_by_label("Title").fill("A long story")
    page.get_by_label("What should the IT desk know?").fill("It began on Monday.")
    use_as(page, None)
    page.get_by_role("button", name="Create the ticket").click()
    expect(page.get_by_text("You are not signed in any more.")).to_be_visible()
    use_as(page, "ben")  # somebody else must not see it
    page.goto(address)
    expect(page.get_by_label("Title")).to_have_value("")
    use_as(page, "anna")
    page.goto(address)
    expect(page.get_by_label("Title")).to_have_value("A long story")
    expect(page.get_by_label("What should the IT desk know?")).to_have_value("It began on Monday.")


@pytest.mark.browser
def test_a_ticket_after_an_answer_that_did_not_help(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    tickets = FakeTicketStore(ModelError("down"))
    page = open_page(make_service(chunks, tickets=tickets))
    ask(page, "May dogs come?")
    page.get_by_role("button", name="Write to the IT desk").click()
    description = page.get_by_label("What should the IT desk know?")
    expect(description).to_have_value("May dogs come?")
    send = page.get_by_role("button", name="Create the ticket")
    send.click()  # the browser itself asks for a title
    assert tickets.tickets == []
    page.get_by_label("Title").fill("A dog in the office")
    send.click()
    expect(page.locator(".confirm .warning")).to_contain_text("Please try again later")
    # Nothing of the text is lost, and the second try works.
    tickets.problem = None
    expect(description).to_have_value("May dogs come?")
    send.click()
    expect(page.get_by_text("Ticket 1 is with the IT desk.")).to_be_visible()


@pytest.mark.browser
def test_the_it_desk_closes_a_ticket(chunks: list[Chunk], open_page: OpenPage) -> None:
    attack = "<img src=x onerror=\"document.title='broken'\">"
    page = open_page(make_service(chunks))
    page.get_by_role("link", name="Tickets").click()
    expect(page.get_by_text("You have no tickets.")).to_be_visible()
    expect(page.locator("#desk")).to_be_hidden()
    page.get_by_label("Title").fill(attack)
    page.get_by_label("What should the IT desk know?").fill(attack)
    page.get_by_role("button", name="Create the ticket").click()
    expect(page.get_by_text("Ticket 1 is with the IT desk.")).to_be_focused()
    expect(page.get_by_label("Title")).to_have_value("")  # ready for the next one
    expect(page.locator("#own")).to_contain_text("Open. Sent on")

    use_as(page, "dana")
    page.reload()
    desk = page.locator("#desk")
    expect(desk).to_contain_text("From Anna Berg (anna@example.com)")
    desk.locator("summary").click()
    expect(desk.locator("details p")).to_have_text(attack)
    done = page.get_by_role("button", name="Ticket 1 is done")
    page.once("dialog", lambda dialog: dialog.dismiss())
    done.click()
    expect(done).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    done.click()
    expect(page.get_by_text("Nothing to do.")).to_be_visible()
    expect(page.get_by_text("Ticket 1 is done.")).to_be_visible()
    expect(page.get_by_role("heading", name="Open tickets of everybody")).to_be_focused()
    expect(page).to_have_title(re.compile("^Tickets"))  # and not "broken"

    use_as(page, "anna")
    page.reload()
    expect(page.locator("#own")).to_contain_text("Done on")


@pytest.mark.browser
def test_two_people_of_the_it_desk_close_the_same_ticket(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    tickets = FakeTicketStore()
    ticket = tickets.create(ANNA.id, uuid4(), "Mouse", "Broken")
    page = open_page(make_service(chunks, tickets=tickets))
    use_as(page, "dana")
    page.goto(f"{page.url}tickets")
    done = page.get_by_role("button", name="Ticket 1 is done")
    expect(done).to_be_visible()
    tickets.close(ticket.id, DANA.id)  # somebody else was faster
    page.once("dialog", lambda dialog: dialog.accept())
    done.click()
    expect(page.get_by_text("There is no such open ticket.")).to_be_visible()
    expect(page.get_by_text("Nothing to do.")).to_be_visible()


@pytest.mark.browser
def test_without_an_it_desk_nothing_offers_a_ticket(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks))
    me = {"id": str(ANNA.id), "name": ANNA.name, "has_tickets": False, "is_help_desk": False}
    page.route("**/api/v1/me", lambda route: route.fulfill(json=me))
    page.reload()
    ask(page)
    expect(page.locator(".answer")).to_be_visible()
    expect(page.get_by_role("button", name="Write to the IT desk")).to_have_count(0)
    expect(page.get_by_role("link", name="Tickets")).to_be_hidden()


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_tickets_on_a_small_phone(
    chunks: list[Chunk], open_page: OpenPage, scheme: Literal["light", "dark"]
) -> None:
    tickets = FakeTicketStore()
    tickets.create(ANNA.id, uuid4(), "a-very-long-title-" * 6, "Broken" * 100)
    page = open_page(make_service(chunks, FakeChatModel("", WRITTEN), tickets=tickets))
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": 320, "height": 490})
    ask(page, "Please open a ticket.")
    expect(page.get_by_label("Title")).to_be_visible()
    check_for_everybody(page)
    use_as(page, "dana")
    page.goto(f"{page.url}tickets")
    page.locator("#to-do summary").click()
    check_for_everybody(page)


# --- Leave ---

MONDAY = date.today() + timedelta(days=35 - date.today().weekday())
FRIDAY = MONDAY + timedelta(days=4)
DAYS = {"first_day": str(MONDAY), "last_day": str(FRIDAY)}
ASK_FOR_LEAVE = "I'd like to take leave on Friday."


@pytest.mark.browser
def test_leave_goes_from_the_chat_to_a_manager_and_back(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    leave = FakeLeaveStore()
    page = open_page(make_service(chunks, FakeChatModel("", DAYS), leave=leave))
    use_as(page, "ben")
    page.reload()
    ask(page, ASK_FOR_LEAVE)
    expect(page.locator(".answer")).to_contain_text("Nothing is sent until you send it")
    form = page.get_by_role("form", name=f"Leave: {ASK_FOR_LEAVE}")
    expect(form.get_by_label("First day")).to_have_value(str(MONDAY))
    # The weekday and the month in words show a mistake better than numbers.
    expect(form).to_contain_text(f"{MONDAY:%A}")
    page.get_by_role("button", name="Do not send it").click()
    page.get_by_role("button", name="Ask for leave").press("Enter")
    expect(page.get_by_label("First day")).to_be_focused()
    assert leave.requests == {}
    page.get_by_role("button", name="Send to a manager").click()
    sent = page.get_by_text("(5 working days), waits for a manager.")
    expect(sent).to_be_focused()
    page.reload()  # it does not ask again
    expect(sent).to_be_visible()
    expect(page.get_by_label("First day")).to_have_count(0)
    conversation = page.url

    use_as(page, "anna")
    page.goto(conversation.split("#")[0])
    page.get_by_role("link", name="Leave").click()
    waiting = page.locator("#to-decide")
    expect(waiting).to_contain_text("From Ben Costa (ben@example.com). Already approved in")
    approve = page.get_by_role("button", name="Approve the leave of Ben Costa")
    page.once("dialog", lambda dialog: dialog.dismiss())
    approve.click()
    expect(approve).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    approve.click()
    expect(page.get_by_text("It is approved.")).to_be_visible()
    expect(page.get_by_text("Nothing waits for you.")).to_be_visible()
    expect(page.get_by_role("heading", name="Waiting for your decision")).to_be_focused()

    use_as(page, "ben")
    page.reload()
    expect(page.locator("#own")).to_contain_text("Approved by Anna Berg.")
    expect(page.locator("#decisions")).to_be_hidden()


@pytest.mark.browser
def test_a_manager_declines_with_a_reason(chunks: list[Chunk], open_page: OpenPage) -> None:
    attack = "<img src=x onerror=\"document.title='broken'\">"
    leave = FakeLeaveStore()
    leave.create(BEN.id, uuid4(), MONDAY, FRIDAY)
    page = open_page(make_service(chunks, leave=leave))
    page.goto(f"{page.url}leave")
    decline = page.get_by_role("button", name="Decline the leave of Ben Costa")
    decline.click()
    reason = page.get_by_label("Why?")
    expect(reason).to_be_focused()
    page.get_by_role("button", name="Back").click()
    expect(decline).to_be_focused()
    decline.click()
    page.get_by_role("button", name="Decline it").click()  # the browser itself asks for a reason
    assert leave.of_user(BEN.id)[0].state == "waiting"
    reason.fill(attack)
    page.get_by_role("button", name="Decline it").click()
    expect(page.get_by_text("It is declined.")).to_be_visible()
    use_as(page, "ben")
    page.reload()
    expect(page.locator("#own")).to_contain_text(f"Declined by Anna Berg: {attack}")
    expect(page).to_have_title(re.compile("^Leave"))  # and not "broken"


@pytest.mark.browser
def test_a_reason_is_not_lost_when_the_manager_does_something_else(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    leave = FakeLeaveStore()
    for person in (BEN, DANA):
        leave.create(person.id, uuid4(), MONDAY, FRIDAY)
    page = open_page(make_service(chunks, leave=leave))
    page.goto(f"{page.url}leave")
    page.get_by_role("button", name="Decline the leave of Ben Costa").click()
    reason = page.get_by_label("Why?")
    reason.fill("Too many are away.")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Approve the leave of Dana").click()
    expect(page.get_by_text("It is approved.")).to_be_visible()
    expect(reason).to_have_value("Too many are away.")
    page.route("**/decision", lambda route: route.abort(), times=1)
    page.get_by_role("button", name="Decline it").click()
    expect(page.get_by_text("The assistant cannot be reached.")).to_be_visible()
    expect(reason).to_have_value("Too many are away.")
    page.get_by_role("button", name="Decline it").click()
    expect(page.get_by_text("It is declined.")).to_be_visible()
    assert leave.of_user(BEN.id)[0].reason == "Too many are away."


@pytest.mark.browser
def test_a_person_asks_for_leave_without_the_chat(chunks: list[Chunk], open_page: OpenPage) -> None:
    leave = FakeLeaveStore()
    page = open_page(make_service(chunks, leave=leave))
    page.goto(f"{page.url}leave")
    expect(page.get_by_text("You have not asked for leave.")).to_be_visible()
    page.get_by_label("First day").fill(str(FRIDAY))
    page.get_by_label("Last day").fill(str(MONDAY))
    send = page.get_by_role("button", name="Send to a manager")
    send.click()
    expect(page.get_by_text("The last day is before the first day.")).to_be_visible()
    page.get_by_label("Last day").fill(str(FRIDAY))
    send.click()
    # The list below says "Waits for a manager.", too.
    news = page.get_by_role("status").filter(has_text="waits for a manager.")
    expect(news).to_be_focused()
    expect(page.get_by_label("First day")).to_have_value("")  # ready for the next one
    withdraw = page.get_by_role("button", name="Withdraw")
    page.once("dialog", lambda dialog: dialog.accept())
    withdraw.click()
    expect(page.get_by_text("You have withdrawn it.")).to_be_visible()
    expect(page.get_by_role("heading", name="Your requests")).to_be_focused()
    expect(withdraw).to_have_count(0)


@pytest.mark.browser
def test_days_that_are_free_again_can_be_sent_from_the_same_form(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    leave = FakeLeaveStore()
    first = uuid4()
    leave.create(ANNA.id, first, MONDAY, FRIDAY)
    page = open_page(make_service(chunks, FakeChatModel("", DAYS), leave=leave))
    ask(page, ASK_FOR_LEAVE)
    send = page.get_by_role("button", name="Send to a manager")
    send.click()
    expect(page.get_by_text("You already have a request for some of these days.")).to_be_visible()
    leave.withdraw(ANNA.id, first)
    send.click()
    sent = page.get_by_text("waits for a manager.")
    expect(sent).to_be_visible()
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.reload()
    expect(sent).to_be_visible()  # and not a second form
    # Anna is a manager. But this page shows nothing about others, so it does not ask for it.
    about_leave = [url for url in asked if "/api/v1/leave" in url]
    assert about_leave
    assert all(url.endswith("?only_own=true") for url in about_leave)
    expect(send).to_have_count(0)


@pytest.mark.browser
def test_two_managers_decide_about_the_same_leave(chunks: list[Chunk], open_page: OpenPage) -> None:
    leave = FakeLeaveStore()
    request = uuid4()
    leave.create(BEN.id, request, MONDAY, FRIDAY)
    page = open_page(make_service(chunks, leave=leave))
    page.goto(f"{page.url}leave")
    approve = page.get_by_role("button", name="Approve the leave of Ben Costa")
    expect(approve).to_be_visible()
    leave.decide(DANA.id, request, approved=False, reason="No")  # somebody else was faster
    page.once("dialog", lambda dialog: dialog.accept())
    approve.click()
    expect(page.get_by_text("Somebody has already decided about this request")).to_be_visible()
    expect(page.get_by_text("Nothing waits for you.")).to_be_visible()
    assert leave.of_user(BEN.id)[0].state == "declined"


@pytest.mark.browser
def test_without_managers_nothing_offers_leave(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks, FakeChatModel("", DAYS)))
    me = {"id": str(ANNA.id), "name": ANNA.name, "has_leave": False, "approves_leave": False}
    page.route("**/api/v1/me", lambda route: route.fulfill(json=me))
    page.reload()
    ask(page, ASK_FOR_LEAVE)
    expect(page.locator(".answer")).to_be_visible()
    expect(page.get_by_label("First day")).to_have_count(0)
    expect(page.get_by_role("link", name="Leave")).to_be_hidden()


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_leave_on_a_small_phone(
    chunks: list[Chunk], open_page: OpenPage, scheme: Literal["light", "dark"]
) -> None:
    leave = FakeLeaveStore()
    leave.create(BEN.id, uuid4(), MONDAY, FRIDAY)
    done = uuid4()
    leave.create(ANNA.id, done, MONDAY, FRIDAY)
    leave.decide(DANA.id, done, approved=False, reason="a-very-long-reason-" * 10)
    page = open_page(make_service(chunks, FakeChatModel("", DAYS), leave=leave))
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": 320, "height": 490})
    ask(page, ASK_FOR_LEAVE)
    expect(page.get_by_label("First day")).to_be_visible()
    check_for_everybody(page)
    page.goto(f"{page.url.split('#')[0]}leave")
    # The buttons are below the text, and not beside it. There, a name would break in the middle.
    text = page.locator("#to-decide li > div").first.bounding_box()
    buttons = page.locator("#to-decide .buttons").bounding_box()
    assert text and buttons
    assert buttons["y"] >= text["y"] + text["height"]
    check_for_everybody(page)
    page.get_by_role("button", name="Decline the leave of Ben Costa").click()
    check_for_everybody(page)


# --- Rating an answer ---


@pytest.mark.browser
def test_a_person_says_if_an_answer_helped(chunks: list[Chunk], open_page: OpenPage) -> None:
    service = make_service(chunks)
    page = open_page(service)
    ask(page)
    page.get_by_role("button", name="Yes, this helped").click()
    thanks = page.locator(".rating .buttons")
    expect(thanks).to_contain_text("You said that this helped.")
    expect(thanks).to_be_focused()  # the button is gone, and the keyboard is still here
    page.reload()
    expect(thanks).to_contain_text("You said that this helped.")

    page.get_by_role("button", name="Change your rating").click()
    page.get_by_role("button", name="No, this did not help").press("Enter")
    reason = page.get_by_label("What was wrong?")
    expect(reason).to_be_focused()
    # Nobody sends something without knowing who reads it.
    expect(page.locator(".rating")).to_contain_text("will read this question")
    assert service.count_ratings() == {"helpful": 1, "unhelpful": 0}
    page.get_by_role("button", name="Cancel").click()
    expect(thanks).to_contain_text("You said that this helped.")

    page.get_by_role("button", name="Change your rating").click()
    page.get_by_role("button", name="No, this did not help").click()
    reason.select_option("It is out of date")
    page.get_by_label("What would be right").fill("<b>Monday</b>")
    page.get_by_role("button", name="Send rating").click()
    expect(thanks).to_contain_text("You said that this did not help.")
    assert service.count_ratings() == {"helpful": 0, "unhelpful": 1}

    page.reload()  # what they wrote is still there, to change it
    page.get_by_role("button", name="Change your rating").click()
    page.get_by_role("button", name="No, this did not help").click()
    expect(reason).to_have_value("outdated")
    expect(page.get_by_label("What would be right")).to_have_value("<b>Monday</b>")
    page.get_by_role("button", name="Cancel").click()
    page.get_by_role("button", name="Take your rating back").click()
    expect(page.locator(".rating")).to_contain_text("Did this answer help you?")
    assert service.count_ratings() == {"helpful": 0, "unhelpful": 0}


@pytest.mark.browser
def test_a_rating_that_did_not_arrive_is_not_lost(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks))
    ask(page)
    page.get_by_role("button", name="No, this did not help").click()
    page.get_by_label("What would be right").fill("On Mondays")
    page.route("**/rating", lambda route: route.abort())
    page.get_by_role("button", name="Send rating").click()
    expect(page.locator(".rating .warning")).to_contain_text("cannot be reached")
    expect(page.get_by_label("What would be right")).to_have_value("On Mondays")
    expect(page.get_by_role("button", name="Send rating")).to_be_focused()
    page.unroute("**/rating")
    page.get_by_role("button", name="Send rating").click()
    expect(page.locator(".rating")).to_contain_text("You said that this did not help.")
    expect(page.locator(".rating .warning")).to_be_empty()


@pytest.mark.browser
def test_only_an_answer_that_we_keep_can_be_rated(
    chunks: list[Chunk], open_page: OpenPage, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = make_service(chunks, FakeChatModel("On Fridays [1]", WRITTEN))
    page = open_page(service)
    ask(page, "My mouse does not move. Please open a ticket.")
    expect(page.get_by_label("Title")).to_be_visible()
    expect(page.locator(".rating")).to_have_count(0)
    monkeypatch.setattr(service, "remember", lambda *arguments: None)
    ask(page)
    expect(page.locator(".answer").last).to_contain_text("On Fridays")
    expect(page.locator(".rating")).to_have_count(0)


@pytest.mark.browser
def test_without_the_model_the_page_still_helps(chunks: list[Chunk], open_page: OpenPage) -> None:
    class NoEmbeddings(FakeEmbeddingModel):
        def embed_question(self, question: str) -> list[float]:
            raise ModelError("private")

    model = FakeChatModel(ModelError("private"))
    service = make_service(chunks, model)
    service._embedding_model = CachedEmbeddingModel(NoEmbeddings(), 0)
    page = open_page(service)
    ask(page)
    expect(page.locator(".answer")).to_contain_text("These pages may already help you")
    expect(page.locator(".reply > .warning")).to_contain_text("a part of the search")
    expect(page.get_by_text("Closest pages")).to_be_visible()
    expect(page.locator(".rating")).to_have_count(0)

    # When the model is back, the same question gets an answer, and only this one is kept.
    model._answer = "On Fridays [1]"
    ask(page)
    expect(page.locator(".answer").last).to_contain_text("On Fridays")
    page.reload()
    expect(page.locator(".answer")).to_have_count(1)


@pytest.mark.browser
def test_a_failure_shows_the_number_of_the_request(
    chunks: list[Chunk], open_page: OpenPage
) -> None:
    page = open_page(make_service(chunks, DatabaseError("The database is gone")))
    with page.expect_response("**/answers/stream") as reply:
        ask(page)
    number = reply.value.headers["handbook-request"]
    expect(page.locator(".reply > .warning")).to_contain_text(f"Number of this request: {number}")
