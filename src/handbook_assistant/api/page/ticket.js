// The form for a ticket to the IT desk. The chat page and the page with the tickets both use it.
//
// This is the only place that sends a ticket, and only when a person presses the button.

import { confirmForm, sentLine } from "/page/confirm_form.js";

export const TICKETS = "/api/v1/tickets";

const TICKET = {
  address: TICKETS,
  className: "confirm",
  fields: [
    { name: "title", label: "Title", options: { maxLength: 120 } },
    {
      name: "description",
      label: "What should the IT desk know?",
      kind: "textarea",
      options: { maxLength: 4000, rows: 5 },
    },
  ],
  send: "Create the ticket",
  cancel: "Do not create it",
};

/** Return a form to check, change and send a ticket. See confirm_form.js for "place". */
export function ticketForm(place, prepared, onSent, onCancel) {
  return confirmForm(place, TICKET, prepared, onSent, onCancel);
}

/** Say what became of a ticket, and where to find it. */
export function ticketLine(ticket) {
  const state = ticket.closed_at ? "is done" : "is with the IT desk";
  return sentLine(`Ticket ${ticket.number} ${state}.`, "/tickets", "Your tickets");
}
