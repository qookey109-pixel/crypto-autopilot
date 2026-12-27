// Starts the hourly coin refresh when its own chain of runs has stopped. GitHub's schedule
// is hours late here, so without this a broken chain leaves the site and the Paper account
// waiting. It can start this one workflow on main and nothing else. It has no public address.
const WORKFLOW =
  "https://api.github.com/repos/qookey109-pixel/crypto-autopilot/actions/workflows/coin-plans-v0-1.yml";
const MINUTE = 60_000;
// A healthy chain always has a run that has not ended: it waits up to 50 minutes, then works
// for at most 90. An older one is stuck and does not count.
const STUCK_AFTER = 180 * MINUTE;
const DUE_AFTER = 55 * MINUTE;

export function isDue(runs, now) {
  const ages = runs.map(run => ({ ended: run.status === "completed", age: now - Date.parse(run.created_at) }));
  if (ages.some(run => Number.isNaN(run.age))) throw new Error("GITHUB_RUN_WITHOUT_TIME");
  return !ages.some(run => run.age < DUE_AFTER || (!run.ended && run.age < STUCK_AFTER));
}

async function github(token, path, init = {}) {
  const response = await fetch(WORKFLOW + path, {
    ...init,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "User-Agent": "refresh-timer",
      "X-GitHub-Api-Version": "2022-11-28"
    },
    signal: AbortSignal.timeout(20_000)
  });
  if (!response.ok) throw new Error(`GITHUB_HTTP_${response.status}`);
  return response;
}

export default {
  // An error marks the run as failed in Cloudflare. The next one, ten minutes later, tries again.
  async scheduled(event, env) {
    if (!env.GITHUB_ACTIONS_TOKEN) throw new Error("GITHUB_ACTIONS_TOKEN_MISSING");
    const { workflow_runs: runs } = await (await github(env.GITHUB_ACTIONS_TOKEN, "/runs?per_page=10")).json();
    if (!Array.isArray(runs)) throw new Error("GITHUB_RUNS_MISSING");
    if (!isDue(runs, event.scheduledTime)) return console.log("On time.");
    await github(env.GITHUB_ACTIONS_TOKEN, "/dispatches", { method: "POST", body: JSON.stringify({ ref: "main" }) });
    console.log("Started the refresh.");
  }
};
