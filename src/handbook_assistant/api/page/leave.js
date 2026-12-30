// The page for leave: ask for it, see what became of it, and decide about others as a manager.

import { showUser } from "/page/account.js";
import { explain, request } from "/page/api.js";
import { element } from "/page/elements.js";
import { days, LEAVE, leaveForm, leaveText, workingDays } from "/page/leave_form.js";

const notice = document.getElementById("notice");
const news = document.getElementById("news");
const place = document.getElementById("new");

let user = null; // who is signed in

// Why a manager wants to decline a request, by its id, until it is sent. The list is built again
// after every change, and the text must not be lost then.
const reasons = new Map();

/** Get the requests, and show them. */
async function show() {
  const { own, to_decide } = await (await request("GET", LEAVE)).json();
  fill("own", own.map(ownRequest), "You have not asked for leave.");
  fill("to-decide", to_decide.map(waitingRequest), "Nothing waits for you.");
}

function fill(id, items, nothing) {
  const list = document.getElementById(id);
  list.replaceChildren(...(items.length ? items : [element("li", "status", nothing)]));
}

function ownRequest(leave) {
  const by = leave.decided_by ? ` by ${leave.decided_by}` : "";
  const state = {
    waiting: "Waits for a manager.",
    approved: `Approved${by}.`,
    declined: `Declined${by}: ${leave.reason}`,
    withdrawn: "You have withdrawn it.",
  }[leave.state];
  const item = entry(days(leave), state);
  if (leave.state === "waiting") {
    const withdraw = button("Withdraw", `Withdraw ${days(leave)}`);
    withdraw.addEventListener("click", () => {
      if (!confirm("Withdraw this request? No manager can approve it then.")) return;
      act(item, "own-title", `${LEAVE}/${leave.id}/withdraw`, undefined, "It is withdrawn.");
    });
    item.append(withdraw);
  }
  return item;
}

function waitingRequest(leave) {
  const from = leave.email ? `${leave.name} (${leave.email})` : leave.name;
  const year = leave.first_day.slice(0, 4);
  const item = entry(
    `${leave.name}: ${days(leave)}`,
    `From ${from}. Already approved in ${year}: ${workingDays(leave.approved_days)}.`,
  );
  const decide = (approved, reason, done) =>
    act(item, "to-decide-title", `${LEAVE}/${leave.id}/decision`, { approved, reason }, done);

  const approve = button("Approve", `Approve the leave of ${leave.name}, ${days(leave)}`);
  approve.addEventListener("click", () => {
    if (!confirm(`Approve the leave of ${leave.name}, ${days(leave)}?`)) return;
    decide(true, "", "It is approved.");
  });
  const decline = button("Decline", `Decline the leave of ${leave.name}, ${days(leave)}`);
  const form = reasonForm(
    leave,
    (reason) => decide(false, reason, "It is declined."),
    () => {
      reasons.delete(leave.id);
      form.replaceWith(buttons);
      decline.focus();
    },
  );
  decline.addEventListener("click", () => {
    reasons.set(leave.id, form.querySelector("input").value);
    buttons.replaceWith(form);
    form.querySelector("input").focus();
  });
  const buttons = element("div", "buttons");
  buttons.append(approve, decline);
  item.append(reasons.has(leave.id) ? form : buttons);
  return item;
}

/** Return a small form for the reason. The person reads it, so nobody declines without one. */
function reasonForm(leave, onDecline, onBack) {
  const form = element("form", "confirm");
  form.setAttribute("aria-label", `Decline the leave of ${leave.name}`);
  const label = element("label", "", "Why? The person will read this.");
  const reason = Object.assign(element("input"), { required: true, maxLength: 500 });
  reason.value = reasons.get(leave.id) ?? "";
  reason.addEventListener("input", () => reasons.set(leave.id, reason.value));
  label.append(reason);
  const back = button("Back");
  back.addEventListener("click", onBack);
  const buttons = element("div", "buttons");
  buttons.append(element("button", "main", "Decline it"), back);
  form.append(label, buttons);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    onDecline(reason.value);
  });
  return form;
}

/** Change one request, then look at all of them again. */
async function act(item, title, address, content, done) {
  item.inert = true; // no second click while the first one is on its way
  notice.textContent = news.textContent = "";
  try {
    await request("POST", address, content);
    news.textContent = done;
  } catch (error) {
    notice.textContent = explain(error); // perhaps somebody else was faster, so look again
  }
  await refresh();
  item.inert = false; // it is still there when we could not look
  // The button is gone in most cases. The keyboard continues at the start of the list.
  if (!item.isConnected) document.getElementById(title).focus();
}

/** Return one line of a list. What people have written is always added as text, never as HTML. */
function entry(title, about) {
  const item = element("li");
  const texts = element("div");
  texts.append(element("p", "", title), element("p", "status", about));
  item.append(texts);
  return item;
}

function button(text, label = text) {
  const created = element("button", "", text);
  created.type = "button";
  created.setAttribute("aria-label", label);
  return created;
}

/** Offer an empty form. After sending, a new one takes its place. */
function offerForm() {
  const label = "New request for leave";
  place.replaceChildren(
    leaveForm({ owner: user.id, key: "leave", label }, {}, async (leave) => {
      offerForm();
      notice.textContent = "";
      news.textContent = leaveText(leave); // after a lost reply, it may be decided already
      news.focus();
      await refresh();
    }),
  );
}

async function refresh() {
  try {
    await show();
  } catch (error) {
    notice.textContent = explain(error);
  }
}

try {
  user = await showUser();
  document.getElementById("decisions").hidden = !user.approves_leave;
  await show();
  offerForm();
} catch (error) {
  notice.textContent = explain(error);
}
