// The login page: say what happened, and remember which page the person wanted to see.

// The address only names a message. If it contained the words, anybody could write a link that
// shows their own text on our page.
const MESSAGES = {
  ended: "You are signed out. On a shared computer, also sign out of your company account.",
  unsure:
    "You are signed out in this browser, but the server could not end your session. " +
    "Please tell the people who run the assistant.",
  failed: "The sign-in did not work. Please try again.",
  blocked: "This account may not use the assistant. Please ask the people who run it.",
  later: "Nobody can sign in at this moment. Please try again in a few minutes.",
};

const address = new URLSearchParams(location.search);
const page = address.get("page");
if (page) {
  document.getElementById("start").href = `/login/start?${new URLSearchParams({ page })}`;
}
const message = address.get("message");
if (Object.hasOwn(MESSAGES, message)) {
  document.getElementById("notice").textContent = MESSAGES[message];
}
