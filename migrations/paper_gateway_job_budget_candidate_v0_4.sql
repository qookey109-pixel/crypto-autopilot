-- Disabled candidate. Install after the V0.3 shared ledger, V0.4 limits,
-- and V0.3 job scope. Only a separately authorized policy owner may add costs.
ALTER TABLE paper_job_claim_v0_1 ADD COLUMN budget_protocol INTEGER;
ALTER TABLE paper_job_claim_v0_1 ADD COLUMN claim_read_allowance INTEGER;

CREATE TABLE paper_writer_cost_v0_4 (
    writer_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    provider_requests INTEGER NOT NULL CHECK (provider_requests BETWEEN 0 AND 9007199254740991),
    r2_class_a INTEGER NOT NULL CHECK (r2_class_a BETWEEN 0 AND 9007199254740991),
    r2_class_b INTEGER NOT NULL CHECK (r2_class_b BETWEEN 0 AND 9007199254740991),
    r2_new_bytes INTEGER NOT NULL CHECK (r2_new_bytes BETWEEN 0 AND 9007199254740991),
    d1_queries INTEGER NOT NULL CHECK (d1_queries BETWEEN 2 AND 9007199254740991),
    d1_rows_read INTEGER NOT NULL CHECK (d1_rows_read BETWEEN 1 AND 9007199254740991),
    d1_rows_written INTEGER NOT NULL CHECK (d1_rows_written BETWEEN 7 AND 9007199254740991),
    d1_storage_growth_bytes INTEGER NOT NULL CHECK (d1_storage_growth_bytes BETWEEN 0 AND 9007199254740991),
    PRIMARY KEY(writer_id, operation),
    CHECK (r2_class_a > 0 OR r2_class_b > 0)
) STRICT;

-- The V0.4 limits table uses SQLite integer affinity. Text and out-of-range
-- values may satisfy its original positive-value checks. In this admission
-- path every ceiling must be present and exactly representable.
CREATE VIEW paper_job_valid_limits_v0_4 AS
SELECT * FROM cloudflare_shared_writer_budget_policy_v0_4
WHERE policy_id = 1
  AND typeof(max_reservations_per_utc_day) = 'integer'
  AND max_reservations_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(provider_requests_per_utc_day) = 'integer'
  AND provider_requests_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(r2_class_a_per_utc_day) = 'integer'
  AND r2_class_a_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(r2_class_b_per_utc_day) = 'integer'
  AND r2_class_b_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(r2_new_bytes_per_utc_day) = 'integer'
  AND r2_new_bytes_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(d1_queries_per_utc_day) = 'integer'
  AND d1_queries_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(d1_rows_read_per_utc_day) = 'integer'
  AND d1_rows_read_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(d1_rows_written_per_utc_day) = 'integer'
  AND d1_rows_written_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(d1_storage_growth_bytes_per_utc_day) = 'integer'
  AND d1_storage_growth_bytes_per_utc_day BETWEEN 1 AND 9007199254740991
  AND typeof(r2_class_a_per_rolling_31_days) = 'integer'
  AND r2_class_a_per_rolling_31_days BETWEEN 1 AND 9007199254740991
  AND typeof(r2_class_b_per_rolling_31_days) = 'integer'
  AND r2_class_b_per_rolling_31_days BETWEEN 1 AND 9007199254740991
  AND typeof(r2_new_bytes_per_rolling_31_days) = 'integer'
  AND r2_new_bytes_per_rolling_31_days BETWEEN 1 AND 9007199254740991;

-- Old clients can still read historical claims. They cannot add a project
-- writer claim without requesting the paired reservation.
CREATE TRIGGER paper_job_budget_client_v0_4 BEFORE INSERT ON paper_job_claim_v0_1
WHEN NEW.writer_id GLOB 'crypto-autopilot:*'
  AND (NEW.budget_protocol IS NOT 4 OR NEW.repository_id != '1336841226')
BEGIN
    SELECT RAISE(ABORT, 'PAPER_WRITER_BUDGET_PROTOCOL_REQUIRED');
END;

CREATE TRIGGER paper_job_debit_v0_4 AFTER INSERT ON paper_job_claim_v0_1
WHEN NEW.budget_protocol = 4
BEGIN
    -- Bound both aggregate scans before opening them. The lifecycle counter is
    -- maintained by the existing reservation insert/delete triggers.
    SELECT RAISE(ABORT, 'PAPER_CLAIM_SCAN_BUDGET_BLOCKED') WHERE NOT EXISTS (
        SELECT 1 FROM cloudflare_shared_writer_lifecycle_policy_v0_3
        WHERE policy_id = 1 AND typeof(NEW.claim_read_allowance) = 'integer'
          AND NEW.claim_read_allowance >= 32
          AND retained_reservations <= (NEW.claim_read_allowance - 32) / 4
    );
    -- An independently created reservation must never be adopted or replaced.
    SELECT RAISE(ABORT, 'PAPER_WRITER_SLOT_ALREADY_RESERVED') WHERE EXISTS (
        SELECT 1 FROM cloudflare_shared_writer_reservations_v0_3
        WHERE writer_id = NEW.writer_id AND slot_id = NEW.slot_id
    );
    INSERT INTO cloudflare_shared_writer_reservations_v0_3 (
        writer_id, slot_id, idempotency_key, slot_at_ms, utc_day, reserved_at_ms,
        provider_requests, r2_class_a, r2_class_b, r2_new_bytes, d1_queries, d1_rows_read, d1_rows_written, d1_storage_growth_bytes
    )
    SELECT NEW.writer_id, NEW.slot_id, NEW.slot_id, CAST(substr(NEW.slot_id, 6) AS INTEGER),
           date(NEW.observed_at_ms / 1000, 'unixepoch'), NEW.observed_at_ms,
           cost.provider_requests, cost.r2_class_a, cost.r2_class_b, cost.r2_new_bytes, cost.d1_queries, cost.d1_rows_read, cost.d1_rows_written, cost.d1_storage_growth_bytes
    FROM paper_writer_cost_v0_4 AS cost
    JOIN paper_job_valid_limits_v0_4 AS policy ON policy.policy_id = 1
    CROSS JOIN (
        SELECT COUNT(*) AS reservations, COALESCE(SUM(provider_requests), 0) AS provider_requests,
               COALESCE(SUM(r2_class_a), 0) AS r2_class_a,
               COALESCE(SUM(r2_class_b), 0) AS r2_class_b,
               COALESCE(SUM(r2_new_bytes), 0) AS r2_new_bytes,
               COALESCE(SUM(d1_queries), 0) AS d1_queries,
               COALESCE(SUM(d1_rows_read), 0) AS d1_rows_read,
               COALESCE(SUM(d1_rows_written), 0) AS d1_rows_written,
               COALESCE(SUM(d1_storage_growth_bytes), 0) AS d1_storage_growth_bytes
        FROM cloudflare_shared_writer_reservations_v0_3 INDEXED BY cloudflare_shared_writer_day_v0_3_idx
        WHERE utc_day = date(NEW.observed_at_ms / 1000, 'unixepoch')
    ) AS daily
    CROSS JOIN (
        SELECT COALESCE(SUM(r2_class_a), 0) AS r2_class_a,
               COALESCE(SUM(r2_class_b), 0) AS r2_class_b,
               COALESCE(SUM(r2_new_bytes), 0) AS r2_new_bytes
        FROM cloudflare_shared_writer_reservations_v0_3 INDEXED BY cloudflare_shared_writer_time_v0_3_idx
        WHERE reserved_at_ms >= NEW.observed_at_ms - 2678400000
    ) AS rolling
    WHERE cost.writer_id = NEW.writer_id
      AND cost.operation = CASE NEW.writer_id
          WHEN 'crypto-autopilot:research-signal-layer-v0-2' THEN 'collect'
          WHEN 'crypto-autopilot:binance-usdm-detailed-training-v0-1' THEN 'compare'
          WHEN 'crypto-autopilot:live-paper-run-coordinator-v0-1' THEN 'coordinate'
          WHEN 'crypto-autopilot:live-paper-run-recovery-v0-1' THEN
              CASE json_type(NEW.operation_scope_json, '$.inputs.repair_missing_result_seals')
                  WHEN 'true' THEN 'repair' WHEN 'false' THEN 'audit' END
      END
      AND daily.reservations < policy.max_reservations_per_utc_day
      AND daily.provider_requests <= policy.provider_requests_per_utc_day - cost.provider_requests
      AND daily.r2_class_a <= policy.r2_class_a_per_utc_day - cost.r2_class_a
      AND daily.r2_class_b <= policy.r2_class_b_per_utc_day - cost.r2_class_b
      AND daily.r2_new_bytes <= policy.r2_new_bytes_per_utc_day - cost.r2_new_bytes
      AND daily.d1_queries <= policy.d1_queries_per_utc_day - cost.d1_queries
      AND daily.d1_rows_read <= policy.d1_rows_read_per_utc_day - cost.d1_rows_read
      AND daily.d1_rows_written <= policy.d1_rows_written_per_utc_day - cost.d1_rows_written
      AND daily.d1_storage_growth_bytes <= policy.d1_storage_growth_bytes_per_utc_day - cost.d1_storage_growth_bytes
      AND rolling.r2_class_a <= policy.r2_class_a_per_rolling_31_days - cost.r2_class_a
      AND rolling.r2_class_b <= policy.r2_class_b_per_rolling_31_days - cost.r2_class_b
      AND rolling.r2_new_bytes <= policy.r2_new_bytes_per_rolling_31_days - cost.r2_new_bytes
      AND NOT EXISTS (SELECT 1 FROM cloudflare_shared_writer_reservations_v0_3
                      WHERE reserved_at_ms > NEW.observed_at_ms);
    -- A NULL limit, missing profile or exceeded ceiling yields no inserted
    -- row. ABORT rolls back the outer claim and all triggered changes.
    SELECT RAISE(ABORT, 'PAPER_WRITER_BUDGET_BLOCKED') WHERE changes() != 1;
END;
