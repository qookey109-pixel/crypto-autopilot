import { afterEach, beforeEach, mock, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import timer, { isDue } from "../../workers/refresh-timer/index.mjs";

const scope = JSON.parse(readFileSync("config/refresh_timer_v0_1.json", "utf8"));
const wrangler = JSON.parse(readFileSync("workers/refresh-timer/wrangler.jsonc", "utf8"));
const now = Date.parse("2026-12-22T16:34:00Z");
const run = (minutes, status = "completed") =>
  ({ status, created_at: new Date(now - minutes * 60_000).toISOString() });
const base = `https://api.github.com/repos/${scope.repository}/actions/workflows/${scope.workflow}`;
const tick = (env = { GITHUB_ACTIONS_TOKEN: "test-token" }) => timer.scheduled({ scheduledTime: now }, env);

let calls;
let answers;
beforeEach(() => {
  calls = [];
  mock.method(console, "log", () => {});
  mock.method(globalThis, "fetch", async (url, init) => { calls.push({ url, ...init }); return answers.shift(); });
});
afterEach(() => mock.restoreAll());

test("leaves a healthy chain alone", () => {
  assert.equal(isDue([run(50, "waiting"), run(51)], now), false);
  assert.equal(isDue([run(100, "in_progress"), run(130)], now), false);
  // A run started by hand can hide the waiting one behind it.
  assert.equal(isDue([run(60), run(62, "waiting")], now), false);
  assert.equal(isDue([run(20)], now), false);
});

test("sees a chain that ended or is stuck", () => {
  assert.equal(isDue([run(55), run(110)], now), true);
  assert.equal(isDue([run(180, "waiting"), run(240)], now), true);
  assert.equal(isDue([], now), true);
  assert.throws(() => isDue([{ status: "completed" }], now), /GITHUB_RUN_WITHOUT_TIME/);
});

test("only reads while the chain is healthy", async () => {
  answers = [Response.json({ workflow_runs: [run(10, "waiting")] })];
  await tick();
  assert.deepEqual(calls.map(call => call.url), [`${base}/runs?per_page=10`]);
});

test("starts the one reviewed workflow on main", async () => {
  answers = [Response.json({ workflow_runs: [run(90)] }), new Response(null, { status: 204 })];
  await tick();
  assert.equal(calls.length, scope.limits.github_requests_per_run);
  assert.equal(calls[1].url, `${base}/dispatches`);
  assert.equal(calls[1].method, "POST");
  assert.deepEqual(JSON.parse(calls[1].body), { ref: scope.ref });
  assert.equal(calls[1].headers.Authorization, "Bearer test-token");
});

test("fails without starting anything when GitHub's answer is unusable", async () => {
  await assert.rejects(tick({}), /GITHUB_ACTIONS_TOKEN_MISSING/);
  answers = [new Response("", { status: 401 }), Response.json({})];
  await assert.rejects(tick(), /GITHUB_HTTP_401/);
  await assert.rejects(tick(), /GITHUB_RUNS_MISSING/);
  assert.equal(calls.length, 2);
});

test("deploys without a public address and inside the free limits", () => {
  assert.equal(timer.fetch, undefined);
  assert.equal(wrangler.workers_dev, false);
  assert.equal(wrangler.preview_urls, false);
  assert.deepEqual(wrangler.triggers.crons, ["4-59/10 * * * *"]);
  assert.equal(scope.limits.runs_per_day, 6 * 24);
  const policy = JSON.parse(readFileSync("config/cloud_free_tier_policy_v0_1.json", "utf8")).cloudflare.workers;
  assert.equal(scope.limits.project_cron_triggers, policy.project_safety_ceiling.cron_triggers);
  assert.ok(scope.limits.cron_triggers <= scope.limits.project_cron_triggers);
});
