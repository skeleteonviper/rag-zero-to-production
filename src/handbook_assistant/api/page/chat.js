// The chat page: show the question, the closest pages, and then the checked answer.
//
// Texts from the model and the handbook are always added as text, never as HTML. So nothing that
// somebody hides in a document can run in the browser of the person who asks.

import { showUser } from "/page/account.js";
import { ask, explain, request } from "/page/api.js";
import {
  deleteConversation,
  isGone,
  openConversation,
  readConversation,
  rememberFor,
} from "/page/conversation.js";
import { CHAT, forgetChatDrafts, readDraft } from "/page/confirm_form.js";
import { element } from "/page/elements.js";
import { LEAVE, leaveForm, leaveLine } from "/page/leave_form.js";
import { ratingPart } from "/page/rating.js";
import { ticketForm, ticketLine, TICKETS } from "/page/ticket.js";

const conversation = document.getElementById("conversation");
const examples = document.getElementById("examples");
const form = document.getElementById("ask");
const field = document.getElementById("question");
const send = document.getElementById("send");
const stop = document.getElementById("stop");
const remove = document.getElementById("delete");
const notice = document.getElementById("notice");

// Where the browser keeps a question that is not sent yet, until the tab is closed.
const DRAFT = "handbook-question";

let user = null; // who is signed in
let running = null; // the question that is being answered, so that "Stop" can end it

form.addEventListener("submit", (event) => {
  event.preventDefault(); // do not load the page again
  const question = field.value.trim();
  if (!question || running) return;
  field.value = "";
  keepDraft();
  answer(question);
});

field.addEventListener("input", keepDraft);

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
    forgetChatDrafts();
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

/** Find out who is signed in, if we do not know it yet. */
async function knowUser() {
  if (user) return;
  user = await showUser();
  rememberFor(user.id);
  restoreDraft();
}

/** Keep the text in the field, so that a person finds it again after they had to sign in. */
function keepDraft() {
  try {
    if (user) sessionStorage.setItem(DRAFT, JSON.stringify({ owner: user.id, text: field.value }));
  } catch {} // some people forbid pages to store anything
}

/** Put it back, but only for the person who has written it. */
function restoreDraft() {
  try {
    const { owner, text } = JSON.parse(sessionStorage.getItem(DRAFT)) ?? {};
    if (owner === user.id) field.value ||= text;
    else sessionStorage.removeItem(DRAFT);
  } catch {}
}

/** After the page is loaded again, show the conversation as it was. */
async function showEarlier() {
  try {
    await knowUser();
    const exchanges = await readConversation();
    if (!exchanges.length) return;
    const sent = await alreadySent(exchanges);
    // At the start, because a fast person may have asked something in the meantime.
    conversation.prepend(
      ...exchanges.flatMap((one) =>
        exchange(one.question, answerParts(one.answer, one.question, sent)),
      ),
    );
    showStarted(true);
    conversation.lastElementChild.scrollIntoView({ block: "nearest" });
  } catch (error) {
    notice.textContent = `Your earlier questions cannot be shown. ${explain(error)}`;
  }
}

/** Return the tickets and requests that came out of this conversation, by their id. */
async function alreadySent(exchanges) {
  const sent = new Map();
  const wanted = [
    [TICKETS, user.has_tickets && exchanges.some((one) => one.answer.proposal)],
    [LEAVE, user.has_leave && exchanges.some((one) => one.answer.leave)],
  ];
  for (const [address] of wanted.filter(([, needed]) => needed)) {
    try {
      const { own } = await (await request("GET", `${address}?only_own=true`)).json();
      for (const one of own) sent.set(one.id, one);
    } catch (error) {
      // The conversation is more important. Sending something again would not make a second one.
      notice.textContent = `We cannot see what you have already sent. ${explain(error)}`;
    }
  }
  return sent;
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

/** Show a question, and everything that we receive for it. */
async function answer(question) {
  showStarted(true);
  notice.textContent = "";
  const status = element("p", "status");
  const [asked, reply] = exchange(question, [status]);
  conversation.append(asked, reply);
  field.focus();
  reply.scrollIntoView({ block: "nearest" });

  running = new AbortController();
  showRunning(true);
  // From the start: a model may have to read the message before we can search.
  let clock = startClock(status, "Searching the handbook…");
  let understood = [];
  const { signal } = running;
  try {
    await knowUser();
    const conversationId = await openConversation(signal);
    for await (const { name, data } of ask(question, conversationId, signal)) {
      if (name === "question") understood = understoodAs(data.understood_as, question);
      if (name === "pages") {
        clearInterval(clock);
        clock = startClock(status, "Writing the answer…");
        show(reply, [...understood, status, ...pageList("Closest pages", data)]);
      }
      if (name === "answer") show(reply, answerParts(data, question));
    }
  } catch (error) {
    const stopped = signal.aborted;
    if (error.status === 401) {
      field.value ||= question; // it is still there after signing in again
      keepDraft();
    }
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
    show(reply, [reason, ...rest, again, ...ticketParts(null, question)]);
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

/** Return the parts of a checked answer: text, warnings, a ticket and pages. */
function answerParts(checked, question, sent = new Map()) {
  const { understood_as, outcome, text, pages, unknown_numbers, names_missing_page, contacts } =
    checked;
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
  if (contacts.length) {
    // Most of all, a false page wants a password. The person may not think of that at this moment.
    const advice = "Check this contact before you use it, and never send your password to anybody";
    parts.push(warning(`${advice}: ${contacts.join(", ")}`));
  }
  if (checked.is_limited) {
    parts.push(
      warning("Only a part of the search worked for this answer. A better page may be missing."),
    );
  }
  const action = checked.leave
    ? leaveParts(checked.leave, question, sent)
    : ticketParts(checked.proposal, question, sent);
  // A prepared action is no answer. And one that we could not keep has no id to rate it with.
  const rating = checked.id && outcome !== "proposed" ? [ratingPart(checked, question)] : [];
  return [...parts, ...rating, ...action, ...list];
}

/** Show a prepared request for leave, or what became of it. */
function leaveParts(proposal, question, sent) {
  if (!user?.has_leave) return [];
  const place = { owner: user.id, key: CHAT + proposal.id, label: `Leave: ${question}` };
  const leave = sent.get(proposal.id);
  const button = element("button", "", "Ask for leave");
  button.type = "button";
  button.setAttribute("aria-label", `Ask for leave: ${question}`);
  return formParts(place, leave, readDraft(place), leaveForm, leaveLine, proposal, button);
}

/** Show a prepared ticket, or a button for people who still need help after the answer. */
function ticketParts(proposal, question, sent = new Map()) {
  if (!user?.has_tickets) return [];
  const place = {
    owner: user.id,
    key: CHAT + (proposal?.id ?? question),
    label: `Ticket about: ${question}`,
  };
  const ticket = proposal && sent.get(proposal.id);
  const button = element("button", "", "Write to the IT desk");
  button.type = "button";
  button.setAttribute("aria-label", `Write to the IT desk about: ${question}`);
  const draft = readDraft(place);
  const start = proposal ?? { description: question };
  const parts = formParts(place, ticket, draft, ticketForm, ticketLine, start, button);
  return proposal || draft ? parts : [button];
}

/**
 * Return a form for something that is prepared, or a line that says what became of it.
 *
 * "makeForm" and "makeLine" come from the file of this kind of action. "Do not send it" puts the
 * button in the place of the form, and the button brings the form back.
 */
function formParts(place, sent, draft, makeForm, makeLine, prepared, button) {
  const form = makeForm(
    place,
    prepared,
    (created) => {
      const line = makeLine(created);
      form.replaceWith(line);
      line.focus();
    },
    () => {
      form.replaceWith(button);
      button.focus();
    },
  );
  button.addEventListener("click", () => {
    button.replaceWith(form);
    form.querySelector("input").focus();
  });
  if (!sent) return [form];
  // A change that came too late is still here, so that the person can send it too.
  return draft && isOther(draft, sent) ? [makeLine(sent), form] : [makeLine(sent)];
}

/** Has the person changed something after this was sent? */
function isOther(draft, sent) {
  const { owner, id, ...written } = draft;
  return Object.entries(written).some(([name, text]) => text.trim() !== sent[name]);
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
