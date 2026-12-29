// Ask the web API, and read the events of its reply one by one.

/** An error with a text that we can show to the person. */
export class Problem extends Error {}

/**
 * Send a question, and give back each event: {name: "pages", data: [...]} and so on.
 *
 * The browser has a tool for event streams, "EventSource", but it cannot send a question in the
 * body of a request. A question in the address would end up in the logs of every server.
 */
export async function* ask(question, signal) {
  let response;
  try {
    response = await fetch("/api/v1/answers/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new Problem("The assistant cannot be reached. Please check your connection.");
  }
  if (!response.ok) throw new Problem(await explain(response));

  try {
    for await (const event of readEvents(response.body)) {
      if (event.name === "problem") throw new Problem(event.data.detail);
      yield event;
      if (event.name === "answer") return; // nothing important can follow
    }
  } catch (error) {
    if (signal.aborted || error instanceof Problem) throw error;
    throw new Problem("The connection was lost. Please ask again.");
  }
  // The server can stop in the middle. Then the reply ends without an answer.
  throw new Problem("The connection was lost. Please ask again.");
}

/** Return the server's own explanation, or a general one if something else has replied. */
async function explain(response) {
  try {
    const { detail, errors } = await response.json();
    if (detail) return [detail, ...(errors ?? []).map((error) => `(${error.message})`)].join(" ");
  } catch {
    // Not our server, but for example a proxy in between, which answers in its own way.
  }
  return "Something went wrong. Please try again later.";
}

/** Split a stream of bytes into events. An empty line ends each event. */
async function* readEvents(body) {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let text = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    // The network cuts the text at any place, so keep an unfinished event for the next round.
    const blocks = (text + value).split("\n\n");
    text = blocks.pop();
    for (const block of blocks) {
      const fields = block.split("\n").map((line) => line.split(/: (.*)/s));
      const { event, data } = Object.fromEntries(fields);
      if (event) yield { name: event, data: JSON.parse(data) }; // ": ping" has no name
    }
  }
}
