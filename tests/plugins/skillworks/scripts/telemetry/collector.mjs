import { createServer } from "node:http";
import { finished } from "node:stream/promises";

export async function collector({ holds = false } = {}) {
  const received = [];
  const held = [];
  let arrived;
  const arrival = new Promise((resolve) => (arrived = resolve));
  const answer = (response) => {
    response.writeHead(200, { "content-type": "application/json" });
    response.end("{}");
  };
  const server = createServer((request, response) => {
    let body = "";
    request.on("data", (chunk) => (body += chunk));
    request.on("end", () => {
      received.push({ path: request.url, type: request.headers["content-type"], body: JSON.parse(body) });
      if (holds) held.push(response);
      else answer(response);
      arrived();
    });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    endpoint: `http://127.0.0.1:${server.address().port}`,
    received,
    arrival,
    // A failure here shows that the sender closed its request and did not wait for the answer.
    letGo: () => Promise.all(held.map((response) => {
      const answered = finished(response);
      answer(response);
      return answered;
    })),
    close: () => {
      const closed = new Promise((resolve) => server.close(resolve));
      server.closeAllConnections();
      return closed;
    },
  };
}

// A port that was just let go refuses the next connection.
export async function refusingEndpoint() {
  const { endpoint, close } = await collector();
  await close();
  return endpoint;
}

export function recordsIn(request) {
  return request.body.resourceLogs.flatMap((resource) => resource.scopeLogs.flatMap((scope) => scope.logRecords));
}

export function attributes(record) {
  return Object.fromEntries(record.attributes.map(({ key, value }) => [key, plain(value)]));
}

export function plain(value) {
  if ("stringValue" in value) return value.stringValue;
  if ("arrayValue" in value) return value.arrayValue.values.map(plain);
  throw new Error(`an attribute value this test does not read: ${JSON.stringify(value)}`);
}
