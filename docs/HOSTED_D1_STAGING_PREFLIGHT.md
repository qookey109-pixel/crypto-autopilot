# Hosted D1 staging verification

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER. Draft for protected-main review.

## Input and results

The default manual choice `preflight` validates the same protected settings as
`probe` in both roles. It sends no D1 requests. A success reports
`CONFIG_VALIDATED_NO_TRANSPORT`. It does not establish the truth of the
account measurements, database identity, funding, or ownership of a slot.
Select `probe` only under the existing reviewed staging authority. The staging
success marker remains `D1_PROBE_PASS` from both roles. Neither mode runs Paper.

Both modes require a first-attempt main dispatch and the exact run ID and
commit in the protected environment. A second dispatch has a different ID
and needs separately bound evidence. Never reuse a previous configuration
or paste any of it into a PR, log, artifact or chat.

Use the measured coverage time for `measured_through` and the observation
time for `checked_at`. Each needs a full date, hours, minutes, seconds and
an explicit zone. Prefer ISO 8601 with a Z suffix or a signed HH:MM offset.
A space followed by UTC also denotes zero offset. At most six fractional
digits are accepted. Unknown offsets, including -00:00, are rejected.

The watermark must precede or equal the observation, which cannot be in the
future. The watermark must be from the current UTC day and at most 300 seconds
old on every send. Do not fill a missing watermark with an observation,
runner, or dashboard refresh time. A missing account-wide measurement or
exclusive writer guarantee blocks execution. The existing free plan, fixed
20-attempt allocation, target and headroom checks still apply.

## GitHub-hosted test entry point

Run `python -m unittest discover -s tests -p 'test_d1_probe_two_processes.py' -v`
and the existing transport diagnostics in CI. The isolated subprocesses deny
network access and use synthetic data. A valid preflight creates no transport
trace or database. An explicit synthetic probe must retain one owner per role
after competing claims and a database reopen. No real secret is required.

## Diagnosing a blocked preflight

On evidence rejection after a matching run and commit, the no-send preflight
preserves the first initialization reason. It can also report several fixed
labels in `evidence_issues`. There are no raw values or user-supplied field
names. The list only explains failures. It cannot override admission.

- Check the observation timestamp separately from the measured coverage time.
  Invalid or unknown coverage, a future reading, coverage after observation,
  a different UTC day, and age above 300 seconds are separate conditions.
- Resolve unknown coverage, plan, exclusive writer or reservation evidence with
  the protected source. The 2026-12-10 dashboard receipt has a null watermark
  and unknown external usage. Its low displayed counters cannot authorize a run.
- Use verified remaining capacity after pending work, including other consumers.
  The staging envelope needs 80,000 reads, 200 writes and 196,608 bytes.
  Reject estimates larger than the entire project ceilings of 4,000,000 daily
  reads, 75,000 daily writes or 4,000,000,000 total bytes. The ceilings are
  upper bounds. They are never defaults for missing usage.
- Obtain fresh evidence if the job waited too long. A dispatch timestamp never
  establishes coverage. Each transport still rechecks the original watermark.

A successful staging claim requires exactly one integer change with a positive
row write count. Each conflicting claim requires integer zero changes and zero
writes. Boolean change flags provide no confirmation. Treat an ambiguous result
as unresolved and stop without retrying.
