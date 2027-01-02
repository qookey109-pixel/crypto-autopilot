// Prepared adapter. Registered project claims also debit the shared workload ledger.
// The caller must prepay this write and supply verified, server-derived values.
// No Worker route, D1 binding, table creation or live execution is authorized.
import { isManualWriter, normalizeManualInputs, validGitOid } from "./manual-dispatch.mjs";
const INSERT = "INSERT INTO paper_job_claim_v0_1 " +
  "(repository_id, run_id, attempt, check_run_id, writer_id, slot_id, observed_at_ms, operation_scope_json, budget_protocol, claim_read_allowance) " +
  "SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10 " +
  "WHERE (?9 IS NULL OR EXISTS (SELECT 1 FROM sqlite_schema WHERE type='trigger' AND name='paper_job_debit_v0_4')) " +
  "AND NOT EXISTS (SELECT 1 FROM paper_job_claim_v0_1 INDEXED BY paper_job_observed_clock_v0_2 " +
  "WHERE observed_at_ms > ?7) AND NOT EXISTS " +
  "(SELECT 1 FROM paper_job_claim_v0_1 INDEXED BY paper_job_observed_clock_v0_2 " +
  "WHERE observed_at_ms IS NULL) ON CONFLICT DO NOTHING";
const id = x => typeof x === "string" && /^[1-9][0-9]{0,19}$/.test(x);
export async function claimJobSlot(database, claim, { enabled = false, limits } = {}) {
  if (enabled !== true) return "DISABLED";
  if (!limits || !Number.isSafeInteger(limits.rowsRead) || limits.rowsRead < 1 ||
      !Number.isSafeInteger(limits.rowsWritten) || limits.rowsWritten < 4 ||
      !Number.isSafeInteger(limits.maxDatabaseBytes) || limits.maxDatabaseBytes < 0) return "INVALID";
  if (!claim || !Number.isSafeInteger(claim.observedAtMs) || claim.observedAtMs < 0 ||
      !id(claim.repositoryId) || !id(claim.runId) || claim.attempt !== "1" ||
      !id(claim.checkRunId) || typeof claim.writerId !== "string" ||
      !/^[a-z0-9][a-z0-9:._/-]{0,127}$/.test(claim.writerId) ||
      typeof claim.slotId !== "string" || !/^slot:(0|[1-9][0-9]{0,15})$/.test(claim.slotId)) return "INVALID";
  const slotStart = Number(claim.slotId.slice(5));
  if (!Number.isSafeInteger(slotStart) || claim.observedAtMs < slotStart ||
      claim.observedAtMs - slotStart > 600000 ||
      Math.floor(claim.observedAtMs / 86400000) !== Math.floor(slotStart / 86400000)) return "INVALID";
  let scopeJson = null;
  if (isManualWriter(claim.writerId)) {
    const scope = claim.operationScope;
    const inputs = normalizeManualInputs(claim.writerId, scope?.inputs);
    if (!inputs || typeof scope.sourceSha !== "string" || !/^[a-f0-9]{40}$/.test(scope.sourceSha)) return "INVALID";
    const canonical = { sourceSha: scope.sourceSha, inputs };
    if (Object.hasOwn(inputs, "input_path")) {
      if (!validGitOid(scope.inputBlobSha)) return "INVALID";
      canonical.inputBlobSha = scope.inputBlobSha;
    }
    scopeJson = JSON.stringify(canonical);
  } else if (claim.operationScope != null) return "INVALID";
  const project = claim.writerId.startsWith("crypto-autopilot:");
  if (project && (limits.rowsWritten < 9 || limits.rowsRead < 32)) return "INVALID";
  const statement = project ? INSERT + " RETURNING run_id, check_run_id, writer_id, slot_id" : INSERT;
  try {
    const result = await database.prepare(statement).bind(
      claim.repositoryId, claim.runId, claim.attempt, claim.checkRunId,
      claim.writerId, claim.slotId, claim.observedAtMs, scopeJson, project ? 4 : null, project ? limits.rowsRead : null,
    ).run();
    if (result?.success !== true || result.meta?.total_attempts !== 1 ||
        !Number.isSafeInteger(result.meta?.rows_read) || result.meta.rows_read < 0 ||
        result.meta.rows_read > limits.rowsRead || !Number.isSafeInteger(result.meta?.rows_written) ||
        result.meta.rows_written < 0 || result.meta.rows_written > limits.rowsWritten ||
        !Number.isSafeInteger(result.meta.size_after) || result.meta.size_after < 0 ||
        result.meta.size_after > limits.maxDatabaseBytes) return "REVIEW_REQUIRED";
    if (project && result.meta.changes !== 0) {
      const [row] = result.results ?? [];
      return Number.isSafeInteger(result.meta.changes) && result.meta.changes > 0 &&
        result.meta.changes <= result.meta.rows_written && result.meta.rows_written >= 3 &&
        result.results?.length === 1 && row?.run_id === claim.runId && row.check_run_id === claim.checkRunId &&
        row.writer_id === claim.writerId && row.slot_id === claim.slotId ? "CLAIMED" : "REVIEW_REQUIRED";
    }
    if (result.meta.changes === 1 && result.meta.rows_written >= 1) return "CLAIMED";
    if (result.meta.changes === 0 && result.meta.rows_written === 0) return "DUPLICATE_OR_CONFLICT";
    return "REVIEW_REQUIRED";
  } catch { return "REVIEW_REQUIRED"; }
}

export const R2_READBACK_ROWS = 16;

// This query reads immutable identity and cost evidence. The fresh successful
// claim in admitJob is what permits the one delivery to the workload.
export async function readJobR2Ceilings(database, claim, maxDatabaseBytes) {
  const result = await database.prepare(
    "SELECT r.r2_class_a, r.r2_class_b, r.r2_new_bytes " +
    "FROM paper_job_claim_v0_1 AS j JOIN cloudflare_shared_writer_reservations_v0_3 AS r " +
    "ON r.writer_id=j.writer_id AND r.slot_id=j.slot_id AND r.reserved_at_ms=j.observed_at_ms " +
    "WHERE j.repository_id=?1 AND j.run_id=?2 AND j.attempt='1' AND j.check_run_id=?3 " +
    "AND j.writer_id=?4 AND j.slot_id=?5 AND j.budget_protocol=4 AND j.observed_at_ms=?6 " +
    "AND j.operation_scope_json IS ?7"
  ).bind(claim.repositoryId, claim.runId, claim.checkRunId, claim.writerId, claim.slotId,
    claim.observedAtMs, claim.operationScope ? JSON.stringify(claim.operationScope) : null).run();
  const meta = result?.meta;
  if (result?.success !== true || meta?.total_attempts !== 1 || meta.changes !== 0 ||
      meta.rows_written !== 0 || !Number.isSafeInteger(meta.rows_read) || meta.rows_read < 1 ||
      meta.rows_read > R2_READBACK_ROWS || !Number.isSafeInteger(meta.size_after) ||
      meta.size_after < 0 || meta.size_after > maxDatabaseBytes || result.results?.length !== 1)
    throw Error("R2 reservation readback unverified");
  const row = result.results[0];
  if (!row || ["r2_class_a", "r2_class_b", "r2_new_bytes"].some(key =>
    !Number.isSafeInteger(row[key]) || row[key] < 0)) throw Error("R2 reservation limits invalid");
  return row;
}
