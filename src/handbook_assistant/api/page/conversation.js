// Remember which conversation this browser is in. The conversation itself is on the server.

import { Problem, request } from "/page/api.js";

const ADDRESS = "/api/v1/conversations";
// Where the browser keeps the id, also after it was closed. Other programs on this computer may
// use the same address, so the name says whose it is.
const NAME = "handbook-conversation";

// Some people forbid pages to store anything. Then we only remember it until the page is closed.
let id = null;
restore();

function restore() {
  try {
    id = localStorage.getItem(NAME);
  } catch {}
}

function remember(newId) {
  id = newId;
  try {
    localStorage.setItem(NAME, id);
  } catch {}
}

function forget() {
  try {
    // Another tab may already be in a new conversation. Leave that one alone.
    if (localStorage.getItem(NAME) === id) localStorage.removeItem(NAME);
  } catch {}
  id = null;
}

/** Return the id of the conversation, and start one if there is none. */
export async function openConversation(signal) {
  if (!id) restore(); // perhaps another tab has started one
  if (!id) remember((await (await request("POST", ADDRESS, undefined, signal)).json()).id);
  return id;
}

/** Return all earlier questions and answers. */
export async function readConversation() {
  if (!id) return [];
  try {
    return (await (await request("GET", `${ADDRESS}/${id}`)).json()).exchanges;
  } catch (error) {
    if (!isGone(error)) throw error;
    return []; // it was deleted somewhere else, so there is nothing to show
  }
}

/** Delete it from the server for good. */
export async function deleteConversation() {
  try {
    if (id) await request("DELETE", `${ADDRESS}/${id}`);
  } catch (error) {
    if (!isGone(error)) throw error;
  }
  forget();
}

/** Is this the server's way to say that the conversation does not exist? Then forget its id. */
export function isGone(error) {
  const gone = error instanceof Problem && error.status === 404;
  if (gone) forget();
  return gone;
}
