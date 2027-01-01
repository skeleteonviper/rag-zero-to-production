// The page with a person's own data: show what we keep, and delete all conversations.

import { showUser } from "/page/account.js";
import { explain, request } from "/page/api.js";
import { forgetChatDrafts } from "/page/confirm_form.js";
import { element } from "/page/elements.js";

const notice = document.getElementById("notice");
const button = document.getElementById("delete");

document.getElementById("download").addEventListener("click", async (event) => {
  const clicked = event.target;
  clicked.disabled = true;
  notice.textContent = "";
  try {
    // Not an ordinary link: with that, a problem would be saved as if it were the file.
    const file = URL.createObjectURL(await (await request("POST", "/api/v1/me/data")).blob());
    const link = element("a");
    link.href = file;
    link.download = "my-handbook-data.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(file), 60000); // the browser is still saving it
  } catch (error) {
    warn(error);
  }
  clicked.disabled = false;
});

button.addEventListener("click", async () => {
  if (!confirm("Delete all your conversations for good?")) return;
  button.disabled = true;
  try {
    await request("DELETE", "/api/v1/me/conversations");
  } catch (error) {
    warn(error);
    button.disabled = false;
    return;
  }
  forgetChatDrafts();
  notice.className = "";
  notice.textContent = "All your conversations are deleted.";
  await show().catch(() => {}); // only the numbers. The conversations are gone in any case
});

/** Show what we keep. The numbers come from the server, so they are always true. */
async function show() {
  const kept = await (await request("GET", "/api/v1/me/privacy")).json();
  document.getElementById("things").replaceChildren(
    ...[
      `Your conversations: ${kept.conversations} now. Each one is deleted ` +
        `${days(kept.conversation_days)} after its last question. If you say that an answer did ` +
        "not help you, the people who look after the assistant can read this question, its answer " +
        "and your comment, without your name. If it belongs to an earlier question, they may " +
        "also see words from that one.",
      "Your account: your name and your e-mail address, as the login service tells them, and " +
        "your groups while you are signed in. It is deleted, with everything that belongs to it, " +
        `${days(kept.account_days)} after your last sign-in.`,
      "A record of what you did: when you signed in, from which documents you got pages, and " +
        "what you changed. For the IT desk and for managers, also when you looked at the open " +
        "tickets or requests of others. And when the team has read an answer that did not help " +
        "you. " +
        "It has no questions and no answers. Each line is deleted after " +
        `${days(kept.record_days)}.`,
      ...(kept.ticket_days
        ? [
            "Your tickets: the IT desk sees them with your name and your e-mail address. Each one " +
              `is deleted ${days(kept.ticket_days)} after it was closed.`,
          ]
        : []),
      ...(kept.leave_days
        ? [
            "Your requests for leave: managers see them with your name and your e-mail address. " +
              "They also see how many days are already approved for you. Each request is deleted " +
              `${days(kept.leave_days)} after its last day. If you decide about the leave of ` +
              "others, they see your name and your reason.",
          ]
        : []),
      ...(kept.answer_minutes
        ? [
            "For a short time, the server also remembers answers, and the meaning of a question as " +
              "numbers, to be quick when somebody asks the same. It does not remember who has " +
              "asked. After at most " +
              `${kept.answer_minutes === 1 ? "one minute" : `${kept.answer_minutes} minutes`}, ` +
              "they are no longer used. This is also true for the answers in a conversation that you delete.",
          ]
        : []),
      ...(kept.backup_days
        ? [
            "Backups, in case something breaks: they are encrypted, and only used to bring the " +
              "assistant back. What was deleted normally leaves them after " +
              `${days(kept.backup_days)}.`,
          ]
        : []),
      "How often you ask in an hour and in a day, because there are limits.",
    ].map((text) => element("li", "", text)),
  );
  document.getElementById("model").textContent =
    kept.sent_to.length === 0
      ? "Your questions are only read by models on the same computer as the assistant."
      : `To find an answer, your question is sent to: ${kept.sent_to.join(", ")}. For a question ` +
        "such as \"And in August?\", the last questions and answers are sent along, and for a " +
        "ticket or a request for leave the last questions. " +
        "The people who run it decide how long they keep it.";
  button.disabled = kept.conversations === 0;
}

function days(number) {
  return number === 1 ? "one day" : `${number} days`;
}

function warn(error) {
  notice.className = "warning";
  notice.textContent = explain(error);
}

try {
  await showUser();
  await show();
} catch (error) {
  warn(error);
}
