// Show who is signed in, and notice when that changes. Every page uses this.

import { actFor, look, request } from "/page/api.js";

const ADDRESS = "/api/v1/me";
const LOOK_AGAIN = 60000; // milliseconds

let shown = null; // the person whose things are on this page

/** Show the person's name, and return what the server knows about them. */
export async function showUser() {
  try {
    shown = await (await request("GET", ADDRESS)).json();
  } catch (error) {
    signInIfNeeded(error);
    throw error;
  }
  actFor(shown.id);
  document.getElementById("user").textContent = shown.name;
  // Only some companies use these. A page has no link to itself.
  offer("tickets", shown.has_tickets);
  offer("leave", shown.has_leave);
  return shown;
}

function offer(id, exists) {
  const link = document.getElementById(id);
  if (link) link.hidden = !exists;
}

function signInIfNeeded(error) {
  if (error.status !== 401) return;
  location.replace(`/login?${new URLSearchParams({ page: location.pathname })}`);
}

// Several people may share a computer. Since this page was opened, somebody else may have used
// another window to sign in. Or the session has ended, because the person went away. Then nobody
// must see their things.
document.addEventListener("visibilitychange", checkUser);
window.addEventListener("focus", checkUser);
setInterval(checkUser, LOOK_AGAIN);

async function checkUser() {
  if (document.visibilityState !== "visible" || !shown) return;
  try {
    await look(ADDRESS);
  } catch (error) {
    if (error.status === 412) location.reload(); // somebody else has signed in
    signInIfNeeded(error); // without a connection, we leave the page alone
  }
}

// The "back" button of the browser can show an old page from its memory. Load it again instead.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});
