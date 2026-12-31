// Below an answer: did it help? A person can rate it, change their mind, and take the rating back.
//
// The team can read the question and the answer when somebody says that it did not help. The form
// says so before the person sends anything.

import { explain, request } from "/page/api.js";
import { element } from "/page/elements.js";

const REASONS = {
  wrong: "It is wrong",
  incomplete: "Something important is missing",
  outdated: "It is out of date",
  not_found: "The handbook has the answer, but I did not get it",
  other: "Something else",
};

const NOTICE =
  "The people who look after the assistant will read this question, its answer and your comment, " +
  "to improve the assistant. If it belongs to an earlier question, they may also see words from " +
  "that one. They do not see your name there.";

/** Return the part of the page for the rating of one answer. The question is for its labels. */
export function ratingPart(answer, question) {
  const part = element("div", "rating");
  const address = `/api/v1/answers/${answer.id}/rating`;
  const problem = element("p", "warning");
  problem.setAttribute("role", "status"); // a screen reader reads out a new text here
  let rating = answer.rating;

  /** Send a change. When it has worked, show the new state, and keep the keyboard here. */
  async function change(method, wanted) {
    problem.textContent = "";
    const pressed = document.activeElement;
    for (const one of part.querySelectorAll("button, select, textarea")) one.disabled = true;
    try {
      await request(method, address, wanted);
      rating = wanted ?? null;
      show(rating ? thanks() : ask()).focus();
    } catch (error) {
      for (const one of part.querySelectorAll("button, select, textarea")) one.disabled = false;
      problem.textContent = explain(error);
      // The button was switched off, so it has lost the keyboard. But the person may have moved on.
      if (document.activeElement === document.body) pressed.focus();
    }
  }

  function show(content) {
    part.replaceChildren(content, problem);
    return content;
  }

  /** The question, with two buttons. */
  function ask() {
    const line = group(element("span", "status", "Did this answer help you?"));
    line.append(
      button("Yes", `Yes, this helped: ${question}`, () => change("PUT", { is_helpful: true })),
      button("No", `No, this did not help: ${question}`, () =>
        show(form()).querySelector("select").focus(),
      ),
    );
    return line;
  }

  /** What to tell us when it did not help. */
  function form() {
    const around = element("form", "confirm");
    around.setAttribute("aria-label", `Why did this not help: ${question}`);
    const reason = element("select");
    for (const [name, text] of Object.entries(REASONS)) reason.add(new Option(text, name));
    const comment = element("textarea");
    Object.assign(comment, { maxLength: 1000, rows: 3 });
    if (rating && !rating.is_helpful) {
      reason.value = rating.reason;
      comment.value = rating.comment;
    }
    const buttons = element("div", "buttons");
    buttons.append(
      element("button", "main", "Send rating"),
      button("Cancel", `Cancel: ${question}`, () => show(rating ? thanks() : ask()).focus()),
    );
    around.append(
      labelled("What was wrong?", reason),
      labelled("What would be right, or where is it? (optional)", comment),
      element("p", "status", NOTICE),
      buttons,
    );
    around.addEventListener("submit", (event) => {
      event.preventDefault();
      change("PUT", { is_helpful: false, reason: reason.value, comment: comment.value.trim() });
    });
    return around;
  }

  /** What the person has said, and how to change it. */
  function thanks() {
    const said = rating.is_helpful ? "that this helped" : "that this did not help";
    const line = group(element("span", "status", `Thank you. You said ${said}.`));
    line.append(
      button("Change", `Change your rating: ${question}`, () => show(ask()).focus()),
      button("Take back", `Take your rating back: ${question}`, () => change("DELETE")),
    );
    return line;
  }

  show(rating ? thanks() : ask());
  return part;
}

/** A line with a text and buttons. The keyboard can continue here when another part is gone. */
function group(text) {
  const line = element("div", "buttons");
  line.tabIndex = -1;
  line.append(text);
  return line;
}

function button(text, label, action) {
  const created = element("button", "", text);
  created.type = "button";
  created.setAttribute("aria-label", label);
  created.addEventListener("click", action);
  return created;
}

function labelled(text, input) {
  const label = element("label", "", text);
  label.append(input);
  return label;
}
