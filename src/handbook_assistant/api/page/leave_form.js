// The form to ask for leave. The chat page and the page with the leave both use it.
//
// This is the only place that sends a request, and only when a person presses the button.

import { confirmForm, sentLine } from "/page/confirm_form.js";

export const LEAVE = "/api/v1/leave";

// Without the last possible day, some browsers accept a year with six digits.
const DAY = { type: "date", max: "9999-12-31" };

const REQUEST = {
  address: LEAVE,
  className: "confirm",
  fields: [
    { name: "first_day", label: "First day", options: DAY },
    { name: "last_day", label: "Last day", options: DAY },
  ],
  send: "Send to a manager",
  cancel: "Do not send it",
  // With the weekdays, people notice a wrong date much sooner.
  describe: ({ first_day, last_day }) =>
    first_day && last_day ? `${longDay(first_day)} to ${longDay(last_day)}` : "",
};

const STATES = {
  waiting: "waits for a manager",
  approved: "is approved",
  declined: "was declined",
  withdrawn: "was withdrawn",
};

/** Return a form to check, change and send a request. See confirm_form.js for "place". */
export function leaveForm(place, prepared, onSent, onCancel) {
  return confirmForm(place, REQUEST, prepared, onSent, onCancel);
}

/** Say what became of a request, and where to find it. */
export function leaveLine(leave) {
  return sentLine(leaveText(leave), "/leave", "Your leave");
}

/** The same without the link. */
export function leaveText(leave) {
  return `Your leave, ${days(leave)}, ${STATES[leave.state]}.`;
}

/** Return the days as people say them: "3 May 2027 to 7 May 2027 (5 working days)". */
export function days({ first_day, last_day, working_days }) {
  const period =
    first_day === last_day ? shortDay(first_day) : `${shortDay(first_day)} to ${shortDay(last_day)}`;
  return `${period} (${workingDays(working_days)})`;
}

export function workingDays(count) {
  return `${count} working ${count === 1 ? "day" : "days"}`;
}

function shortDay(day) {
  return asDate(day).toLocaleDateString("en-GB", { dateStyle: "medium" });
}

function longDay(day) {
  return asDate(day).toLocaleDateString("en-GB", { dateStyle: "full" });
}

/** A day alone has no time zone. With a time, the browser does not move it to the day before. */
function asDate(day) {
  return new Date(`${day}T00:00`);
}
