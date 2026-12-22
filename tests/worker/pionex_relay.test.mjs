import { afterEach, beforeEach, mock, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import relay from "../../workers/pionex-relay/index.mjs";

const scope = JSON.parse(readFileSync("config/pionex_price_relay_v0_2.json", "utf8"));
const upgrade = { Origin: scope.allowed_origin, Upgrade: "websocket" };

let calls;
let answer;
const ask = (path = scope.path, headers = upgrade, method = "GET") =>
  relay.fetch(new Request(`https://relay.example${path}`, { method, headers }));

beforeEach(() => {
  calls = [];
  // Node's Response cannot carry status 101, so a plain object stands in for it.
  answer = () => ({ status: 101, webSocket: {} });
  mock.method(globalThis, "fetch", async (...args) => { calls.push(args); return answer(); });
});
afterEach(() => mock.restoreAll());

test("joins the dashboard to the one reviewed public stream", async () => {
  const joined = answer();
  answer = () => joined;
  assert.equal(await ask(), joined);
  assert.equal(calls.length, scope.limits.pionex_connections_per_relay_request);
  // Only the upgrade goes to Pionex: no origin, cookie or address of the visitor.
  assert.deepEqual(calls[0], [scope.source, { headers: { Upgrade: "websocket" } }]);
});

test("reports a refusal or an unreachable source without trying again", async () => {
  for (const status of [200, 403, 429, 500]) {
    answer = () => new Response("", { status });
    const response = await ask();
    assert.equal(response.status, 503);
    assert.deepEqual(await response.json(), { error: `PIONEX_HTTP_${status}` });
  }
  answer = () => { throw new TypeError("network"); };
  assert.deepEqual(await (await ask()).json(), { error: "PIONEX_UNREACHABLE" });
  assert.equal(calls.length, 5);
});

test("answers other sites, paths and methods without asking Pionex", async () => {
  assert.equal((await ask(scope.path, { ...upgrade, Origin: "https://example.com" })).status, 403);
  assert.equal((await ask(scope.path, { Upgrade: "websocket" })).status, 403);
  assert.equal((await ask(scope.path, { Origin: scope.allowed_origin })).status, 426);
  assert.equal((await ask("/v1/pionex/usdt-perp")).status, 404);
  assert.equal((await ask(scope.path, upgrade, "POST")).status, 405);
  assert.equal((await ask("/")).status, 200);
  assert.equal(calls.length, 0);
});
