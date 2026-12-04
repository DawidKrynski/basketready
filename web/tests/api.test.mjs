import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { api, ApiError } from "../src/api.ts";

const originalFetch = globalThis.fetch;
globalThis.__FIXTURES__ = true;
afterEach(() => { globalThis.fetch = originalFetch; });

function reply(body, status = 200, contentType = "application/json") {
  globalThis.fetch = async () => new Response(body, {
    status, headers: { "Content-Type": contentType },
  });
}

test("successful decision retains request guards and exact version", async () => {
  globalThis.fetch = async (url, options) => {
    assert.equal(url, "/api/basketready/v1/decisions/I/decide");
    assert.equal(options.credentials, "same-origin");
    assert.equal(options.cache, "no-store");
    assert.equal(options.method, "POST");
    assert.equal(options.headers["X-BasketReady-Request"], "1");
    assert.deepEqual(JSON.parse(options.body), { option: "A", planVersion: "v1" });
    assert.ok(options.signal instanceof AbortSignal);
    return new Response('{"replayed":true}', { headers: { "Content-Type": "application/json" } });
  };
  assert.deepEqual(await api("/decisions/I/decide", { option: "A", planVersion: "v1" }), { replayed: true });
});

for (const body of ["{", "", "null", "[]", "true", '"text"']) {
  test(`invalid successful payload fails explicitly: ${JSON.stringify(body)}`, async () => {
    reply(body);
    await assert.rejects(api("/pack-plan"), (error) =>
      error instanceof ApiError && error.status === 502 && error.message.includes("Reload"));
  });
}

for (const body of ["{", "null", '{"message":{"unexpected":true}}']) {
  test(`error response preserves HTTP status: ${JSON.stringify(body)}`, async () => {
    reply(body, 503);
    await assert.rejects(api("/pack-plan"), (error) =>
      error instanceof ApiError && error.status === 503 && error.message === "Request failed (503)");
  });
}

test("stale decision keeps its conflict status and message", async () => {
  reply('{"error":"stale-plan","message":"Reload the plan"}', 409);
  await assert.rejects(api("/decisions/I/decide", {}), (error) =>
    error instanceof ApiError && error.status === 409 && error.message === "Reload the plan");
});

test("invalid planning data remains an actionable server validation error", async () => {
  reply('{"error":"invalid-planning-data","message":"Correct the source records"}', 422);
  await assert.rejects(api("/pack-plan"), (error) =>
    error instanceof ApiError && error.status === 422 && error.message === "Correct the source records");
});

test("sign-in redirect is presented as an expired session", async () => {
  reply("<html>Sign in</html>", 200, "text/html");
  await assert.rejects(api("/pack-plan"), (error) => error instanceof ApiError && error.status === 401);
});

test("ambiguous network failure does not resubmit a decision", async () => {
  let calls = 0;
  globalThis.fetch = async () => { calls++; throw new TypeError("Network unavailable"); };
  await assert.rejects(api("/decisions/I/decide", { option: "A", planVersion: "v1" }), TypeError);
  assert.equal(calls, 1);
});
