// Create elements of a page.

/** Create one element. "textContent" makes sure that its text is never read as HTML. */
export function element(name, className = "", text = "") {
  const created = document.createElement(name);
  created.className = className;
  created.textContent = text;
  return created;
}
