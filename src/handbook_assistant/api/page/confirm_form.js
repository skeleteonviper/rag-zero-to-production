// A form for something that a model has prepared. The person checks it, changes it, and sends it.
//
// Nothing is sent before the person presses the button. The forms for a ticket and for leave both
// use this file, so both are careful in the same way.

import { explain, request } from "/page/api.js";
import { element } from "/page/elements.js";

// Where the browser keeps a text that is not sent yet, until the tab is closed. A person may write
// for so long that they have to sign in again.
const DRAFT = "handbook-form-";
export const CHAT = "chat-"; // the beginning of the key when the form is in a conversation

/**
 * Return a form.
 *
 * "place" says who writes it and where: {owner, key, label}. With the first two, the form finds its
 * draft again. The id belongs to the form, so pressing the button twice sends only one thing.
 *
 * "what" describes the form: {address, className, fields, send, cancel, describe}. Each field is
 * {name, label, kind, options}. "describe" turns the content into a line below the fields.
 * Without "onCancel", there is no button to cancel.
 */
export function confirmForm(place, what, prepared, onSent, onCancel) {
  const start = readDraft(place) ?? prepared;
  let { id = crypto.randomUUID() } = start;
  const form = element("form", what.className);
  // A conversation can have several forms. The label tells a screen reader which one this is.
  form.setAttribute("aria-label", place.label);
  const inputs = what.fields.map((one) => [one.name, field(form, one, start[one.name] ?? "")]);
  const content = () => Object.fromEntries(inputs.map(([name, input]) => [name, input.value]));

  const description = element("p", "status");
  description.id = `about-${id}`;
  const problem = element("p", "warning");
  problem.setAttribute("role", "status"); // a screen reader reads out a new text here
  const send = element("button", "main", what.send);
  const buttons = element("div", "buttons");
  buttons.append(send);
  if (onCancel) {
    const cancel = element("button", "", what.cancel);
    cancel.type = "button";
    cancel.addEventListener("click", () => {
      forgetDraft(place);
      onCancel();
    });
    buttons.append(cancel);
  }
  if (what.describe) {
    form.append(description);
    // A screen reader reads it out together with the button, just before the person sends it.
    send.setAttribute("aria-describedby", description.id);
  }
  form.append(problem, buttons);
  const describe = () => (description.textContent = what.describe?.(content()) ?? "");
  describe();

  form.addEventListener("input", () => {
    keepDraft(place, { id, ...content() });
    describe();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const sending = content();
    // Also in case the page is loaded again before the reply is here: then the id is the same.
    keepDraft(place, { id, ...sending });
    problem.textContent = "";
    allow(form, false); // nobody can change or cancel what is already on its way
    try {
      const sent = await (await request("PUT", `${what.address}/${id}`, sending)).json();
      forgetDraft(place);
      onSent(sent);
    } catch (error) {
      problem.textContent = explain(error);
      if (error.status === 409) {
        // It has arrived after all, with the text from before. The new one gets its own id.
        id = crypto.randomUUID();
        keepDraft(place, { id, ...sending });
      }
      allow(form, true);
      // The button was switched off, so it has lost the keyboard. But the person may have moved on.
      if (document.activeElement === document.body) send.focus();
    }
  });
  return form;
}

/** Return a line that says what became of something, with a link to the page that has more. */
export function sentLine(text, address, name) {
  const line = element("p", "status", `${text} `);
  const link = element("a", "", name);
  link.href = address;
  line.append(link);
  line.tabIndex = -1; // so that the keyboard can continue here when the form is gone
  return line;
}

/** Return what this person has written here, or null. */
export function readDraft({ owner, key }) {
  try {
    const draft = JSON.parse(sessionStorage.getItem(DRAFT + key));
    return draft?.owner === owner ? draft : null;
  } catch {
    return null; // some people forbid pages to store anything
  }
}

function keepDraft({ owner, key }, content) {
  try {
    sessionStorage.setItem(DRAFT + key, JSON.stringify({ owner, ...content }));
  } catch {}
}

function forgetDraft({ key }) {
  try {
    sessionStorage.removeItem(DRAFT + key);
  } catch {}
}

/** Forget what was written in the forms of the chat, because the conversation is deleted. */
export function forgetChatDrafts() {
  try {
    const names = Object.keys(sessionStorage).filter((name) => name.startsWith(DRAFT + CHAT));
    for (const name of names) sessionStorage.removeItem(name);
  } catch {}
}

function allow(form, allowed) {
  for (const part of form.elements) part.disabled = !allowed;
}

/** Add one field, with its label, and return it. */
function field(form, { label, kind = "input", options = {} }, value) {
  const around = element("label", "", label);
  const input = Object.assign(element(kind), { required: true, ...options });
  input.value = value;
  around.append(input);
  form.append(around);
  return input;
}
