-- Read-only detail inventory for a separately authorized operator.
-- Inspect each approved target; no terminate/cancel/SET/write is performed.
-- No query/application_name is emitted. Restrict retention of client IP/PID data.
-- Absence/redaction/permission failure is HOLD, not zero-session proof.
SELECT clock_timestamp() AS observed_at,
       datname, usename, client_addr, client_port,
       pid, backend_start, state, xact_start, backend_type
FROM pg_stat_activity
WHERE backend_type = 'client backend' AND pid <> pg_backend_pid()
ORDER BY datname, usename, client_addr, pid;
