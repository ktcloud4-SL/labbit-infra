-- LBT-57 review-only PostgreSQL16 observations. No AWS/DB execution in preparation.
-- Run later against each approved target using an existing secure psql service.
-- Never include DSN/password/query text in evidence. This file has SELECT only.
-- A result is an observation, NOT an automatic PASS decision.
SELECT clock_timestamp() AS observed_at,
       current_database() AS database_name,
       current_user AS connection_role,
       inet_server_addr() AS server_address,
       inet_server_port() AS server_port,
       pg_is_in_recovery() AS in_recovery,
       current_setting('default_transaction_read_only') AS default_read_only,
       current_setting('transaction_read_only') AS session_read_only;

-- CASE avoids executing the primary-only function while in recovery.
SELECT clock_timestamp() AS observed_at,
       CASE WHEN pg_is_in_recovery() THEN NULL::pg_lsn
            ELSE pg_current_wal_flush_lsn() END AS primary_flush_lsn,
       pg_last_wal_receive_lsn() AS last_receive_lsn,
       pg_last_wal_replay_lsn() AS last_replay_lsn;

-- Requires authorized observer visibility. Missing/redacted rows/columns = HOLD,
-- not proof of zero sessions. Include all DBs; app sessions need source mapping.
-- No query text, credentials, client application_name, or termination is emitted.
SELECT datname, usename, client_addr, state,
       count(*) AS client_sessions,
       count(*) FILTER (WHERE xact_start IS NOT NULL) AS sessions_in_transaction
FROM pg_stat_activity
WHERE backend_type = 'client backend' AND pid <> pg_backend_pid()
GROUP BY datname, usename, client_addr, state
ORDER BY datname, usename, client_addr, state;

-- Prepared transactions can outlive a session. Unknown prepared work = HOLD.
SELECT database, owner, count(*) AS prepared_transactions
FROM pg_prepared_xacts
GROUP BY database, owner
ORDER BY database, owner;
