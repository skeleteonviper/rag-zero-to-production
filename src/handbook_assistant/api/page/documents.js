// The page with the documents: upload and delete them, and follow the work on each one.
//
// Names of files are always added as text, never as HTML.

import { showUser } from "/page/account.js";
import { explain, look, Problem, request } from "/page/api.js";
import { element } from "/page/elements.js";

const ADDRESS = "/api/v1/documents";
const MAIN = "."; // the name of the main folder
const NO_FOLDER =
  "There is no folder where you can add documents. Please ask the people who run the assistant.";
const LOOK_AGAIN = 2000; // milliseconds, while the worker is busy
const LOOK_RARELY = 15000; // otherwise. Somebody else may change the documents too

const files = document.getElementById("files");
const folder = document.getElementById("folder");
const kinds = document.getElementById("kinds");
const notice = document.getElementById("notice");
const problems = document.getElementById("problems");
const connection = document.getElementById("connection");
const news = document.getElementById("news");
const list = document.getElementById("documents");
const heading = document.getElementById("all");

let user = null; // who is signed in. The server only has to tell us once
let mostBytes = 0; // the server tells us, and before that nobody can choose files
let sending = false;
let timer;
let mustChoose = false; // the chosen folder is gone, so we do not choose another one ourselves
let latest = 0; // only the newest request may change the list

folder.addEventListener("change", () => {
  files.disabled = !folder.value;
  if (folder.value) mustChoose = false;
});

files.addEventListener("change", async () => {
  const chosen = [...files.files];
  if (!chosen.length) return;
  if (!folder.value) {
    // The list came again while the window with the files was open, and the folder was gone.
    files.value = "";
    notice.textContent = "Nothing was sent. Please choose a folder first.";
    return;
  }
  const wasHere = document.activeElement === files; // Safari does not select it after a click
  const target = folder.value; // all files go to the same folder, whatever happens in between
  sending = files.disabled = folder.disabled = true;
  addEventListener("beforeunload", askToStay);
  problems.replaceChildren();
  news.textContent = ""; // it may be about an older version of the same document
  let received = 0;
  // One after the other, so that a large upload does not take the whole connection.
  for (const [place, file] of chosen.entries()) {
    notice.textContent =
      `Sending ${place + 1} of ${chosen.length}: ${file.name}. Please keep this page open.`;
    try {
      await upload(target, file);
      received += 1;
    } catch (error) {
      problems.append(element("li", "", `${file.name}: ${explain(error)}`));
    }
    refresh();
  }
  notice.textContent =
    `${received} of ${chosen.length} received. ` +
    (received ? "You can leave this page now." : "");
  files.value = ""; // so that the same file can be chosen again
  sending = folder.disabled = false;
  files.disabled = !folder.value;
  removeEventListener("beforeunload", askToStay);
  // Give the keyboard its place back, but only if the person has not moved on.
  if (wasHere && document.activeElement === document.body) files.focus();
});

/** Leaving the page now would lose the files that are not sent yet. */
function askToStay(event) {
  event.preventDefault();
}

refresh();

/** Send one file as it is. The server puts it in the handbook when it is complete. */
async function upload(target, file) {
  // The server checks this too. But here a person knows it before they wait for the upload.
  if (file.size > mostBytes) {
    throw new Problem(`This document is too large. The limit is ${mostBytes / 1e6} MB.`);
  }
  await request("PUT", addressOf(target === MAIN ? file.name : `${target}/${file.name}`), file);
}

/** Load the list, and again after a while. */
async function refresh() {
  clearTimeout(timer);
  const mine = ++latest;
  let busy = false;
  try {
    user ??= await showUser();
    document.getElementById("editing").hidden = !user.may_edit;
    const reply = await (await look(ADDRESS)).json();
    if (mine !== latest) return;
    mostBytes = reply.most_bytes;
    files.accept = reply.kinds.join(",");
    showFolders(reply.folders);
    files.disabled = sending || !folder.value;
    setText(kinds, reply.folders.length ? hint(reply) : NO_FOLDER);
    show(reply.documents);
    busy = reply.documents.some(({ status }) => status === "waiting" || status === "running");
    if (busy && !reply.worker_running) {
      setText(
        connection,
        "The program that prepares documents is not running, so the work has to wait. " +
          "Nothing is lost. Please tell the people who run the assistant.",
      );
    } else {
      setText(connection, reply.documents.length ? "" : "There are no documents that you may read.");
    }
  } catch (error) {
    if (mine !== latest) return;
    setText(connection, `The list cannot be loaded. ${explain(error)}`);
  }
  timer = setTimeout(refresh, busy ? LOOK_AGAIN : LOOK_RARELY);
}

/** Say what a person can upload. */
function hint({ kinds, most_bytes }) {
  return (
    `First choose a folder. Kinds: ${kinds.join(", ")}. Up to ${most_bytes / 1e6} MB each. ` +
    "A document with the same name in the same folder replaces the old one. " +
    "Documents in a folder inside another one cannot be replaced here."
  );
}

/** Offer the folders, and say who can read each. Leave a choice alone that somebody has made. */
function showFolders(folders) {
  const options = folders.map(({ name, readers }) => {
    const place = name === MAIN ? "Main folder" : name;
    return new Option(`${place} – can be read by: ${readers.join(", ")}`, name);
  });
  const isSame = (one, other) => one.value === other?.value && one.text === other.text;
  const [chosen] = folder.selectedOptions; // there is none when the page has just been opened
  const still = options.find((one) => isSame(one, chosen));
  // The folder is gone, or other people can read it now. Then the person must choose again.
  // Otherwise a secret document could go to a folder that is open for everybody.
  if (chosen && !still) {
    mustChoose = true;
    if (chosen.value && !sending) {
      notice.textContent = "The folder that you chose has changed. Please choose again.";
    }
  }
  if (options.length !== 1 || mustChoose) options.unshift(new Option("Please choose a folder", ""));
  const old = folder.options;
  if (options.length === old.length && options.every((one, i) => isSame(one, old[i]))) return;
  folder.replaceChildren(...options);
  folder.value = still && !mustChoose ? still.value : options[0].value;
}

/** Show the documents. Change only what is different, so that nobody loses their place. */
function show(documents) {
  const rows = new Map([...list.children].map((row) => [row.dataset.name, row]));
  const names = new Set(documents.map(({ name }) => name));
  const changes = [];
  // First remove what is gone. Then no other row has to move: moving a row in the page takes the
  // keyboard away from its button.
  for (const [name, row] of rows) {
    if (names.has(name)) continue;
    if (row.contains(document.activeElement)) heading.focus();
    row.remove();
    changes.push(`${name} is no longer in the list.`); // deleted, or not for us any more
  }
  documents.forEach((one, place) => {
    const old = rows.get(one.name);
    const row = old ?? newRow(one.name);
    const [state, bar] = row.querySelectorAll(".status, progress");
    setText(state, describe(one));
    state.classList.toggle("warning", one.status === "failed");
    bar.hidden = one.status !== "running" || !one.pieces_total;
    bar.max = one.pieces_total || 1;
    bar.value = one.pieces_done;
    if (list.children[place] !== row) list.insertBefore(row, list.children[place] ?? null);
    // Only the end of the work is news. Every single step would be too much to listen to.
    const isEnd = one.status === "ready" || one.status === "failed";
    if (old && isEnd && row.dataset.status !== one.status) {
      changes.push(`${one.name}: ${describe(one)}`);
    }
    row.dataset.status = one.status;
  });
  if (changes.length) news.textContent = changes.join(" ");
}

/** Leave the same text alone, because a screen reader could read it out again. */
function setText(place, text) {
  if (place.textContent !== text) place.textContent = text;
}

function newRow(name) {
  const row = element("li");
  row.dataset.name = name;
  const bar = element("progress");
  bar.setAttribute("aria-label", `Progress of ${name}`);
  const button = element("button", "", "Delete");
  button.type = "button";
  button.setAttribute("aria-label", `Delete ${name}`);
  button.addEventListener("click", () => remove(name));
  const about = element("div");
  about.append(element("strong", "", name), element("p", "status"), bar);
  row.append(about, ...(user.may_edit ? [button] : []));
  return row;
}

/** Say in words what is happening with a document. */
function describe({ status, is_removal, in_search, pieces_done, pieces_total, problem }) {
  if (status === "ready") return "Ready";
  const now = is_removal
    ? { waiting: "Waiting to be deleted", running: "Being deleted", failed: "Not deleted" }
    : {
        waiting: "Waiting",
        running: pieces_total ? `Preparing: ${pieces_done} of ${pieces_total} pieces` : "Reading",
        failed: in_search ? "Not replaced" : "Not added",
      };
  const sentences = [`${now[status]}.`];
  // While the worker tries again, the problem of the last time is old news.
  if (problem && status !== "running") sentences.push(problem);
  if (in_search) {
    const until = status === "failed" ? "Answers still use" : "Until then, answers use";
    sentences.push(is_removal ? "Answers still use it." : `${until} the old version.`);
  }
  return sentences.join(" ");
}

async function remove(name) {
  if (!confirm(`Delete "${name}" from the handbook for good?`)) return;
  if (!sending) problems.replaceChildren(); // the problems of an upload are still needed
  try {
    await request("DELETE", addressOf(name));
    if (!sending) notice.textContent = "";
    news.textContent = `Answers no longer use ${name}.`;
  } catch (error) {
    problems.append(element("li", "", `${name}: ${explain(error)}`));
    problems.scrollIntoView({ block: "nearest" }); // the person may be far down in the list
  }
  refresh();
}

/** A name can contain signs with a meaning in addresses, such as "?" or "#". */
function addressOf(name) {
  return `${ADDRESS}/${name.split("/").map(encodeURIComponent).join("/")}`;
}
