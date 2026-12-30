// The form for a ticket to the IT desk. The chat page and the page with the tickets both use it.
//
// This is the only place that sends a ticket, and only when a person presses the button.

import { explain, request } from "/page/api.js";
import { element } from "/page/elements.js";

export const TICKETS = "/api/v1/tickets";

/**
 * Return a form to check, change and send a ticket.
 *
 * With the id of a prepared ticket, pressing the button twice still makes only one ticket. The same
 * is true for a new random id, as long as the form is there. Without "onCancel", there is no button
 * to cancel.
 */
export function ticketForm(
  { id = crypto.randomUUID(), title = "", description = "" },
  onSent,
  onCancel,
) {
  const form = element("form", "ticket");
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
    cancel.addEventListener("click", onCancel);
    buttons.append(cancel);
  }
  form.append(problem, buttons);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    send.disabled = true;
    problem.textContent = "";
    try {
      const content = { title: name.value, description: text.value };
      onSent(await (await request("PUT", `${TICKETS}/${id}`, content)).json(), form);
    } catch (error) {
      problem.textContent = explain(error);
      send.disabled = false;
    }
  });
  return form;
}

/** Say that a ticket exists, and where to find it. */
export function ticketLine(ticket) {
  const line = element("p", "status", `Ticket ${ticket.number} is with the IT desk. `);
  const link = element("a", "", "Your tickets");
  link.href = "/tickets";
  line.append(link);
  line.tabIndex = -1; // so that the keyboard can continue here when the form is gone
  return line;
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
