// The form for a ticket to the IT desk. The chat page and the page with the tickets both use it.
//
// This is the only place that sends a ticket, and only when a person presses the button.

import { explain, request } from "/page/api.js";
import { element } from "/page/elements.js";

export const TICKETS = "/api/v1/tickets";

// Where the browser keeps a text that is not sent yet, until the tab is closed. A person may write
// for so long that they have to sign in again.
const DRAFT = "handbook-ticket";

/**
 * Return a form to check, change and send a ticket.
 *
 * "place" says who writes it and for what: {owner, about}. With this, the form finds its draft
 * again. The id belongs to the form, so pressing the button twice still makes only one ticket.
 * Without "onCancel", there is no button to cancel.
 */
export function ticketForm(place, prepared, onSent, onCancel) {
  const start = readDraft(place) ?? prepared;
  const { title = "", description = "" } = start;
  let { id = crypto.randomUUID() } = start;
  const form = element("form", "ticket");
  // A conversation can have several forms. The label tells a screen reader which one this is.
  form.setAttribute("aria-label", place.about ? `Ticket about: ${place.about}` : "New ticket");
  const name = field(form, "Title", "input", title, 120);
  const text = field(form, "What should the IT desk know?", "textarea", description, 4000);
  text.rows = 5;
  const problem = element("p", "warning");
  problem.setAttribute("role", "status"); // a screen reader reads out a new text here
  const send = element("button", "main", "Create the ticket");
  const buttons = element("div", "buttons");
  buttons.append(send);
  if (onCancel) {
    const cancel = element("button", "", "Do not create it");
    cancel.type = "button";
    cancel.addEventListener("click", () => {
      forgetDraft();
      onCancel();
    });
    buttons.append(cancel);
  }
  form.append(problem, buttons);

  form.addEventListener("input", () => {
    keepDraft(place, { id, title: name.value, description: text.value });
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const content = { title: name.value, description: text.value };
    // Also in case the page is loaded again before the reply is here: then the id is the same.
    keepDraft(place, { id, ...content });
    problem.textContent = "";
    allow(form, false); // nobody can change or cancel what is already on its way
    try {
      const ticket = await (await request("PUT", `${TICKETS}/${id}`, content)).json();
      forgetDraft();
      onSent(ticket);
    } catch (error) {
      problem.textContent = explain(error);
      if (error.status === 409) {
        // The first text has arrived after all. The new one becomes a ticket of its own.
        id = crypto.randomUUID();
        keepDraft(place, { id, ...content });
      }
      allow(form, true);
      send.focus(); // a button that was switched off has lost the keyboard
    }
  });
  return form;
}

/** Say what became of a ticket, and where to find it. */
export function ticketLine(ticket) {
  const state = ticket.closed_at ? "is done" : "is with the IT desk";
  const line = element("p", "status", `Ticket ${ticket.number} ${state}. `);
  const link = element("a", "", "Your tickets");
  link.href = "/tickets";
  line.append(link);
  line.tabIndex = -1; // so that the keyboard can continue here when the form is gone
  return line;
}

/** Return what this person has written for this ticket, or null. */
export function readDraft({ owner, about }) {
  try {
    const draft = JSON.parse(sessionStorage.getItem(DRAFT));
    return draft?.owner === owner && draft.about === about ? draft : null;
  } catch {
    return null; // some people forbid pages to store anything
  }
}

function keepDraft({ owner, about }, content) {
  try {
    sessionStorage.setItem(DRAFT, JSON.stringify({ owner, about, ...content }));
  } catch {}
}

function forgetDraft() {
  try {
    sessionStorage.removeItem(DRAFT);
  } catch {}
}

function allow(form, allowed) {
  for (const part of form.elements) part.disabled = !allowed;
}

function field(form, label, kind, value, most) {
  const around = element("label", "", label);
  const input = element(kind);
  input.value = value;
  input.required = true;
  input.maxLength = most;
  around.append(input);
  form.append(around);
  return input;
}
