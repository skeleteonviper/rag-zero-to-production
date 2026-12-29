"""The chat page in a real browser, with a real web server and fake models."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack

import pytest
from axe_playwright_python.sync_playwright import Axe
from fastapi.testclient import TestClient
from playwright.sync_api import Browser, Error, Page, expect, sync_playwright

from api_support import FakeConversationStore, SlowModel, make_service, running, wait_until
from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import QuestionService
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import ModelError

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
    client = TestClient(create_app(make_service(chunks)), base_url="http://127.0.0.1")
    types = {"": "text/html", "page/chat.js": "text/javascript", "page/chat.css": "text/css"}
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
    page = open_page(make_service(chunks, model))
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
    expect(page.locator(".reply .warning", has_text="does not exist any more")).to_be_visible()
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
    expect(second.locator(".reply .warning")).to_be_visible()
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
    expect(page.locator(".reply .warning")).to_be_visible()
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
    page = open_page(make_service(chunks, ModelError("private")))
    ask(page)
    expect(page.locator(".reply .warning")).to_contain_text("cannot write an answer")
    expect(page.get_by_text("private")).to_have_count(0)

    busy = make_service(chunks, questions_at_once=1)
    page = open_page(busy)
    with busy.place():
        ask(page)
        expect(page.locator(".reply .warning")).to_contain_text("try again")

    page = open_page(make_service(chunks, "On 99 days [1][9]"))
    ask(page, "dogs\0")
    expect(page.locator(".reply .warning")).to_contain_text("contains a character that is not text")
    page.reload()
    ask(page)
    expect(page.locator(".reply .warning")).to_contain_text(["99", "a page that we do not have"])


@pytest.mark.browser
def test_a_lost_connection_is_explained(chunks: list[Chunk], open_page: OpenPage) -> None:
    page = open_page(make_service(chunks))
    page.route("**/stream", lambda route: route.fulfill(body="event: pages\ndata: []\n\n"))
    ask(page)
    expect(page.locator(".reply .warning")).to_have_text(
        "The connection was lost. Please ask again."
    )
    page.unroute("**/stream")
    page.route("**/stream", lambda route: route.abort())
    ask(page)
    expect(page.locator(".reply .warning").last).to_contain_text("cannot be reached")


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


def check_for_everybody(page: Page) -> None:
    """Look for what a person with a disability could not use, and for text beside the screen."""
    rules = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
    result = Axe().run(page, options={"runOnly": rules})
    assert result.violations_count == 0, result.generate_report()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
