// The page with the tickets: write a new one, follow your own, and close them as the IT desk.

import { showUser } from "/page/account.js";
import { explain, request } from "/page/api.js";
import { element } from "/page/elements.js";
import { TICKETS, ticketForm } from "/page/ticket.js";

const notice = document.getElementById("notice");
const place = document.getElementById("new");

/** Get the tickets, and show them. */
async function show() {
  const { own, to_do } = await (await request("GET", TICKETS)).json();
  fill("own", own.map(ownTicket), "You have no tickets.");
  fill("to-do", to_do.map(openTicket), "Nothing to do.");
}

function fill(id, items, nothing) {
  const list = document.getElementById(id);
  list.replaceChildren(...(items.length ? items : [element("li", "status", nothing)]));
}

function ownTicket(ticket) {
  const state = ticket.closed_at ? `Done on ${day(ticket.closed_at)}` : "Open";
  return entry(ticket, `${state}. Sent on ${day(ticket.created_at)}.`);
}

function openTicket(ticket) {
  const from = ticket.email ? `${ticket.name} (${ticket.email})` : ticket.name;
  const item = entry(ticket, `From ${from}, ${day(ticket.created_at)}.`);
  const done = element("button", "", "Done");
  done.type = "button";
  done.setAttribute("aria-label", `Ticket ${ticket.number} is done`);
  done.addEventListener("click", async () => {
    if (!confirm(`Is ticket ${ticket.number} done? It leaves this list.`)) return;
    done.disabled = true;
    notice.textContent = "";
    try {
      await request("POST", `${TICKETS}/${ticket.id}/close`);
    } catch (error) {
      notice.textContent = explain(error); // perhaps somebody else was faster, so look again
    }
    await refresh();
  });
  item.append(done);
  return item;
}

/** Return one ticket of a list. What people have written is always added as text, never as HTML. */
function entry(ticket, about) {
  const item = element("li");
  const details = element("details");
  details.append(
    element("summary", "", `${ticket.number}. ${ticket.title}`),
    element("p", "", ticket.description),
  );
  const texts = element("div");
  texts.append(details, element("p", "status", about));
  item.append(texts);
  return item;
}

function day(time) {
  return new Date(time).toLocaleDateString("en-GB", { dateStyle: "medium" });
}

/** Offer an empty form. After sending, a new one takes its place. */
function offerForm() {
  place.replaceChildren(
    ticketForm({}, async (ticket) => {
      offerForm();
      notice.textContent = "";
      await refresh();
      const news = element("p", "", `Ticket ${ticket.number} is with the IT desk.`);
      news.setAttribute("role", "status");
      news.tabIndex = -1;
      place.prepend(news);
      news.focus();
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
  const user = await showUser();
  document.getElementById("desk").hidden = !user.is_help_desk;
  await show();
  offerForm();
} catch (error) {
  notice.textContent = explain(error);
}
