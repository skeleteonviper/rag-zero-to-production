// Talk to the web API, and read the events of an answer one by one.

/** An error with a text that we can show to the person. */
export class Problem extends Error {
  constructor(text, status) {
    super(text);
    this.status = status; // of the reply, such as 404. Without a reply, it is undefined
  }
}

/**
 * Return the explanation of the server. When something failed on its side, add the number of the
 * request: with it, the people who look after the assistant find the reason in the log.
 */
function describe({ detail, status, request: number }) {
  return number && status >= 500 ? `${detail} (Number of this request: ${number})` : detail;
}

/** Return a text that helps the person. */
export function explain(error) {
  if (error instanceof Problem) return error.message;
  console.error(error); // a mistake in our code
  return "Something went wrong.";
}

/**
 * Ask for something that the page wants by itself, not the person.
 *
 * The server does not count this as "using the page". Otherwise, a forgotten page that looks for
 * news every few seconds would keep somebody signed in for hours.
 */
export function look(address) {
  return request("GET", address, undefined, undefined, { "Handbook-Automatic": "yes" });
}

let person = null; // the id of the person who sees this page

/** From now on, the server refuses our requests if somebody else has signed in meanwhile. */
export function actFor(id) {
  person = id;
}

/** Send a request, and return the reply when it is a good one. */
export async function request(method, address, content, signal, headers = {}) {
  const isFile = content instanceof Blob; // we send a file as it is
  if (person) headers = { ...headers, "Handbook-Person": person };
  let response;
  try {
    response = await fetch(address, {
      method,
      headers: isFile || !content ? headers : { ...headers, "Content-Type": "application/json" },
      body: isFile || !content ? content : JSON.stringify(content),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Problem("The assistant cannot be reached. Please check your connection.");
  }
  if (!response.ok) throw new Problem(await reasonOf(response), response.status);
  return response;
}

/**
 * Send a question, and give back each event: {name: "pages", data: [...]} and so on.
 *
 * The browser has a tool for event streams, "EventSource", but it cannot send a question in the
 * body of a request. A question in the address would end up in the logs of every server.
 */
export async function* ask(question, conversationId, signal) {
  const content = { question, conversation_id: conversationId };
  const response = await request("POST", "/api/v1/answers/stream", content, signal);
  try {
    for await (const event of readEvents(response.body)) {
      if (event.name === "problem") throw new Problem(describe(event.data), event.data.status);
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
async function reasonOf(response) {
  try {
    const problem = await response.json();
    const { detail, errors } = problem;
    if (detail) return [describe(problem), ...(errors ?? []).map((error) => `(${error.message})`)].join(" ");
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
