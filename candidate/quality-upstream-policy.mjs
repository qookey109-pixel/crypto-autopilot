// Disabled isolation candidate, not production authorization or an upstream identity assertion.
export const QUALITY = Object.freeze({
  repository: "qookey109-pixel/crypto-autopilot", repositoryId: "1336841226", workflowId: "340936187",
  workflowPath: ".github/workflows/research-signal-quality-v0-1.yml", jobName: "quality",
});

export function allowsPreparedQualityEvent(policy, event) {
  return event === "workflow_run" && policy?.allowPreparedQualityUpstream === true &&
    Object.entries(QUALITY).every(([k,v]) => policy[k]===v) &&
    /^[a-f0-9]{40}$/.test(policy.sha ?? "") && policy.workflowSha === policy.sha &&
    policy.workflowRef === QUALITY.repository + "/" + QUALITY.workflowPath + "@refs/heads/main" &&
    Array.isArray(policy.allowedEvents) && policy.allowedEvents.length === 1 &&
    policy.allowedEvents[0] === "workflow_run";
}