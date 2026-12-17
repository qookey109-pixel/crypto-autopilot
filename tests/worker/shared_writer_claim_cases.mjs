import { readFileSync } from "node:fs";

export function installBudgetSchema(db) {
  for (const file of [
    "cloudflare_shared_writer_admission_v0_3.sql",
    "cloudflare_shared_writer_budget_policy_v0_4.sql",
    "paper_gateway_job_budget_candidate_v0_4.sql",
  ]) db.exec(readFileSync(new URL("../../migrations/" + file, import.meta.url), "utf8"));
}

export const writers = [
  "crypto-autopilot:research-signal-layer-v0-2",
  "crypto-autopilot:binance-usdm-detailed-training-v0-1",
  "crypto-autopilot:live-paper-run-coordinator-v0-1",
  "crypto-autopilot:live-paper-run-recovery-v0-1"
];
export const reservations = "cloudflare_shared_writer_reservations_v0_3";
export const limitsTable = "cloudflare_shared_writer_budget_policy_v0_4";
export const metrics = ["provider_requests","r2_class_a","r2_class_b","r2_new_bytes","d1_queries","d1_rows_read","d1_rows_written","d1_storage_growth_bytes"];

export function seedBudget(db) {
  db.exec("UPDATE cloudflare_shared_writer_lifecycle_policy_v0_3 " +
    "SET max_lifetime_writer_identities=4, max_active_reservations=100");
  const identity = db.prepare("INSERT INTO cloudflare_shared_writer_identities_v0_3 VALUES (?, 'ACTIVE', ?, 0)");
  for (const writer of writers) identity.run(writer, "a".repeat(64));
  const limits = ["max_reservations_per_utc_day", ...metrics.map(key => key + "_per_utc_day"),
    ...["r2_class_a", "r2_class_b", "r2_new_bytes"].map(key => key + "_per_rolling_31_days")];
  db.exec("UPDATE " + limitsTable + " SET " + limits.map(key => key + "=1000000").join(", "));
  const profile = db.prepare("INSERT INTO paper_writer_cost_v0_4 VALUES (?, ?, 1, ?, ?, ?, 2, 8, 16, 128)");
  for (const [index, operation] of ["collect", "compare", "coordinate", "audit", "repair"].entries()) {
    const recovery = operation === "audit" || operation === "repair";
    profile.run(writers[Math.min(index, 3)], operation, recovery ? 8 : 1,
      recovery ? 64 : index + 1, recovery ? 16384 : 128);
  }
}

// Exercise real SQLite triggers and totals; synthetic D1 row metering is
// separate from the hosted accounting that must precede activation.
export function runClaimStatement(db, statement, args) {
  const prepared = db.prepare(statement);
  if (statement.startsWith("SELECT r.r2_class_a")) {
    return { success: true, results: prepared.all(...args), meta: {
      changes: 0, total_attempts: 1, rows_read: 4, rows_written: 0, size_after: 1024,
    } };
  }
  if (!statement.includes(" RETURNING ")) {
    const { changes } = prepared.run(...args);
    return { success: true, meta: { changes, total_attempts: 1, rows_read: 1, rows_written: changes, size_after: 1024 } };
  }
  const total = () => db.prepare("SELECT total_changes() AS n").get().n;
  const before = total();
  const results = prepared.all(...args);
  const changes = total() - before;
  return { success: true, results, meta: { changes, total_attempts: 1, rows_read: 32,
    rows_written: changes ? 9 : 0, size_after: 1024 } };
}
