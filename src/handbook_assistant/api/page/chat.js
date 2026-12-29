// The chat page: show the question, the closest pages, and then the checked answer.
//
// Texts from the model and the handbook are always added as text, never as HTML. So nothing that
// somebody hides in a document can run in the browser of the person who asks.

import { ask, Problem } from "/page/api.js";
import {
  deleteConversation,
  isGone,
  openConversation,
  readConversation,
} from "/page/conversation.js";

const conversation = document.getElementById("conversation");
const examples = document.getElementById("examples");
const form = document.getElementById("ask");
const field = document.getElementById("question");
const send = document.getElementById("send");
const stop = document.getElementById("stop");
const remove = document.getElementById("delete");
const notice = document.getElementById("notice");

let running = null; // the question that is being answered, so that "Stop" can end it

form.addEventListener("submit", (event) => {
  event.preventDefault(); // do not load the page again
  const question = field.value.trim();
  if (!question || running) return;
  field.value = "";
  answer(question);
});

field.addEventListener("keydown", (event) => {
  // While a person chooses a letter, for example in Japanese, Enter only confirms that letter.
  // Safari says this with the old number 229.
  const choosing = event.isComposing || event.keyCode === 229;
  if (event.key === "Enter" && !event.shiftKey && !choosing) {
    event.preventDefault();
    if (!running) form.requestSubmit();
  }
});

stop.addEventListener("click", () => running?.abort());

examples.addEventListener("click", (event) => {
  if (event.target.matches("button") && !running) answer(event.target.textContent);
});

remove.addEventListener("click", async () => {
  if (!confirm("Delete this conversation for good?")) return;
  running?.abort();
  document.body.inert = true; // a question in this moment would be deleted too
  try {
    await deleteConversation();
    conversation.replaceChildren();
    notice.textContent = "";
    showStarted(false);
  } catch (error) {
    notice.textContent = explain(error);
  }
  document.body.inert = false;
  field.focus();
});

showEarlier();

/** After the page is loaded again, show the conversation as it was. */
async function showEarlier() {
  try {
    const exchanges = await readConversation();
    if (!exchanges.length) return;
    // At the start, because a fast person may have asked something in the meantime.
    conversation.prepend(
      ...exchanges.flatMap((one) => exchange(one.question, answerParts(one.answer, one.question))),
    );
    showStarted(true);
    conversation.lastElementChild.scrollIntoView({ block: "nearest" });
  } catch (error) {
    notice.textContent = `Your earlier questions cannot be shown. ${explain(error)}`;
  }
}

/** Before the first question there are examples, and after it something to delete. */
function showStarted(started) {
  examples.hidden = started;
  remove.hidden = !started;
}

/** Return the elements of a question and its reply. */
function exchange(question, parts) {
  const reply = element("div", "reply");
  reply.append(...parts);
  return [element("p", "question", question), reply];
}

/** Return a text that helps the person. */
function explain(error) {
  if (error instanceof Problem) return error.message;
  console.error(error); // a mistake in our code
  return "Something went wrong.";
}

/** Show a question, and everything that we receive for it. */
async function answer(question) {
  showStarted(true);
  notice.textContent = "";
  const status = element("p", "status", "Searching the handbook…");
  const [asked, reply] = exchange(question, [status]);
  conversation.append(asked, reply);
  field.focus();
  reply.scrollIntoView({ block: "nearest" });

  running = new AbortController();
  showRunning(true);
  let clock;
  let understood = [];
  const { signal } = running;
  try {
    const conversationId = await openConversation(signal);
    for await (const { name, data } of ask(question, conversationId, signal)) {
      if (name === "question") understood = understoodAs(data.understood_as, question);
      if (name === "pages") {
        clock = startClock(status, "Writing the answer…");
        show(reply, [...understood, status, ...pageList("Closest pages", data)]);
      }
      if (name === "answer") show(reply, answerParts(data, question));
    }
  } catch (error) {
    const stopped = signal.aborted;
    // If the conversation was deleted somewhere else, "Ask again" starts a new one.
    isGone(error);
    const again = element("button", "", "Ask again");
    again.type = "button";
    again.addEventListener("click", () => {
      if (!running) answer(question);
    });
    // Keep the pages if we already have them. They may be all that the person needs.
    const reason = stopped ? element("p", "status", "Stopped.") : warning(explain(error));
    const rest = [...reply.children].filter((part) => part !== status);
    show(reply, [reason, ...rest, again]);
  } finally {
    clearInterval(clock);
    running = null;
    showRunning(false);
  }
}

/** Put new parts into a reply, without disturbing a person who is reading. */
function show(reply, parts) {
  const { top, bottom } = reply.getBoundingClientRect();
  const visible = bottom > 0 && top < window.innerHeight;
  const focused = reply.contains(document.activeElement) && document.activeElement.textContent;
  const opened = [...reply.querySelectorAll("details[open] summary")].map((old) => old.textContent);

  reply.replaceChildren(...parts);
  // A page that was open or selected stays so, if it is still there.
  const pages = [...reply.querySelectorAll("summary")];
  for (const page of pages) {
    if (opened.includes(page.textContent)) page.parentElement.open = true;
  }
  // Do not pull a person back who has scrolled to an older answer.
  const next = pages.find((page) => page.textContent === focused) ?? pages[0] ?? field;
  if (focused) next.focus({ preventScroll: !visible });
  if (visible) reply.scrollIntoView({ block: "nearest" });
}

function showRunning(isRunning) {
  // Do not lose the place of a keyboard user when the button disappears.
  if (document.activeElement === (isRunning ? send : stop)) field.focus();
  send.hidden = isRunning;
  stop.hidden = !isRunning;
}

/** Count the seconds, so that a person sees that something still happens. */
function startClock(status, text) {
  const started = Date.now();
  const seconds = element("span");
  seconds.setAttribute("aria-hidden", "true"); // a screen reader would read every single second
  status.replaceChildren(text, " ", seconds);
  return setInterval(() => {
    seconds.textContent = `${Math.round((Date.now() - started) / 1000)} s`;
  }, 1000);
}

/** Say how we completed a follow-up question, so that a person notices a misunderstanding. */
function understoodAs(completed, question) {
  return completed === question ? [] : [element("p", "status", `Understood as: ${completed}`)];
}

function warning(text) {
  return element("p", "warning", text);
}

/** Return the parts of a checked answer: text, warnings and pages. */
function answerParts(checked, question) {
  const { understood_as, outcome, text, pages, unknown_numbers, names_missing_page } = checked;
  const found = outcome === "answered";
  const list = pageList(found ? "Pages" : "Closest pages", pages);
  const openPage = new Map(pages.map((page, place) => [page.number, list[place + 1]]));
  const answer = element("p", "answer");
  // Split "24 days [1]." into "24 days ", "1" and ".". Every second part is a number.
  text.split(/\[(\d+)\]/).forEach((part, place) => {
    const page = place % 2 ? openPage.get(Number(part)) : null;
    answer.append(page ? sourceButton(part, page) : place % 2 ? `[${part}]` : part);
  });
  const parts = [...understoodAs(understood_as, question), answer];
  if (unknown_numbers.length) {
    parts.push(warning(`Please check: not in the pages: ${unknown_numbers.join(", ")}`));
  }
  if (names_missing_page) {
    parts.push(warning("Please check: a part of this names a page that we do not have."));
  }
  return [...parts, ...list];
}

/** Make the [1] in an answer open its page. */
function sourceButton(number, page) {
  const button = element("button", "source", number);
  button.type = "button";
  button.setAttribute("aria-label", `Open page ${number}`);
  button.addEventListener("click", () => {
    page.open = true;
    page.firstChild.focus();
  });
  return button;
}

/** Return a heading, and one part to open for each page. */
function pageList(heading, pages) {
  if (!pages.length) return [];
  return [
    element("h2", "", heading),
    ...pages.map(({ number, title, text }) => {
      const page = element("details");
      page.append(element("summary", "", `${number}. ${title}`), element("p", "", text));
      return page;
    }),
  ];
}

/** Create one element. "textContent" makes sure that its text is never read as HTML. */
function element(name, className = "", text = "") {
  const created = document.createElement(name);
  created.className = className;
  created.textContent = text;
  return created;
}
