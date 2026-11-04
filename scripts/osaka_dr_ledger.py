"""Synthetic DB COMMIT ledger. prepare/compare/seal are offline; DB actions are explicit.

Uses psql and the existing synthetic organization's classes, without product DDL.
DB protocol ACK is NOT Backend HTTP ACK, and its receipt is NOT server commit time.
"""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import stat
import subprocess
import tempfile
import threading
import time
import uuid

import generate_osaka_synthetic as synthetic


def utc():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def save(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def validate_fixture(document):
    """Accept only this generator's synthetic scope, never arbitrary row/SQL input."""
    rows = document["rows"]
    expected = synthetic.fixture(document["run_id"], len(rows["users"]) - 1,
                                 rows["organizations"][0]["created_at"])
    if any(document.get(key) != value for key, value in expected.items()):
        raise ValueError("Fixture differs from the canonical synthetic scope")
    if not re.fullmatch(r"[0-9a-f]{40}", document["app_revision"]):
        raise ValueError("App revision required")
    migrations = document["migrations"]
    if not migrations or len({m["version"] for m in migrations}) != len(migrations):
        raise ValueError("Exact nonempty migration baseline required")
    for item in migrations:
        if (type(item["version"]) is not int or not 0 < item["version"] < 2**63
                or not re.fullmatch(r"[0-9]+_[a-z0-9_]+\.sql", item["name"])
                or int(item["name"].split("_")[0]) != item["version"]
                or not re.fullmatch(r"[0-9a-f]{64}", item["checksum"])):
            raise ValueError("Invalid migration identity")
    image = document.get("backend_digest")
    if image is not None and not re.fullmatch(r"ghcr\.io/ktcloud4-sl/backend@sha256:[0-9a-f]{64}", image):
        raise ValueError("Invalid immutable Backend image")


def marker(document, sequence):
    request = str(uuid.uuid5(uuid.UUID(document["run_id"]), f"LBT57_DR_LEDGER/{sequence}"))
    return {"sequence": sequence, "request_id": request, "row": {
        "id": request, "organization_id": document["fixture_id"],
        "name": f"LBT57_DR_MARKER_{sequence}_{request}",
        # Fixed synthetic payload, deliberately unrelated to ACK/commit clock.
        "created_at": document["rows"]["organizations"][0]["created_at"]}}


def prepare(fixture_path, output, count=10, interval=1.0, owner="seobin", verifier="heechul", max_duration=60):
    document = json.loads(Path(fixture_path).read_text(encoding="utf-8"))
    validate_fixture(document)
    if type(count) is not int or not 1 <= count <= 1000 or not 0.1 <= interval <= 60 or count * interval > 3600:
        raise ValueError("Require count 1..1000, interval 0.1..60s, bounded duration <=3600s")
    if type(max_duration) is not int or not 1 <= max_duration <= 3600 or count * interval > max_duration:
        raise ValueError("Require explicit elapsed limit 1..3600s covering candidate schedule")
    if not owner.strip() or not verifier.strip() or owner == verifier:
        raise ValueError("Distinct owner and second verifier required")
    run = {"format": "LBT57_DB_LEDGER_V1", "prepared_at_utc": utc(), "fixture": document,
           "count": count, "interval_seconds": interval, "max_duration_seconds": max_duration,
           "owner": owner, "verifier": verifier,
           "measurement": "SYNTHETIC_DB_PROTOCOL_COMMIT_ACK_ONLY",
           "original_data_rpo": "NOT_MEASURED", "rpo_seconds": None,
           "server_success_ack_at_utc": None, "clock_evidence": "NOT_YET_ATTACHED",
           "shared_storage_root": None, "shared_storage_acl_verified": False,
           "external_upload_verified": False, "schedule_status": "CANDIDATE_NOT_TEAM_AGREEMENT"}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    save(output / "run.json", run)
    return run


def load_run(directory):
    run = json.loads((Path(directory) / "run.json").read_text(encoding="utf-8"))
    validate_fixture(run["fixture"])
    if (run["format"] != "LBT57_DB_LEDGER_V1" or type(run["count"]) is not int
            or not 1 <= run["count"] <= 1000 or not 0.1 <= run["interval_seconds"] <= 60
            or type(run["max_duration_seconds"]) is not int or not 1 <= run["max_duration_seconds"] <= 3600
            or run["count"] * run["interval_seconds"] > run["max_duration_seconds"]):
        raise ValueError("Invalid bounded run configuration")
    return run


@contextmanager
def exclusive(directory):
    lock = Path(directory) / ".collector.lock"
    descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.close(descriptor)
        yield
    finally:
        lock.unlink()


class Events:
    def __init__(self, path, run):
        self.path, self.run, self.previous = Path(path), run, "0" * 64
        self.stream = self.path.open("x", encoding="utf-8", newline="\n")

    def append(self, kind, **fields):
        event = {"kind": kind, "event_id": str(uuid.uuid4()), "at_utc": utc(),
                 "monotonic_ns": time.monotonic_ns(), "run_id": self.run["fixture"]["run_id"],
                 "fixture_id": self.run["fixture"]["fixture_id"], "run_sha256": digest(self.run),
                 "previous_sha256": self.previous, **fields}
        event["sha256"] = digest(event)
        self.stream.write(canonical(event) + "\n")
        self.stream.flush()
        os.fsync(self.stream.fileno())
        self.previous = event["sha256"]
        return event

    def close(self):
        self.stream.close()


def read_events(path, run):
    data = Path(path).read_bytes()
    if not data or not data.endswith(b"\n"):
        raise ValueError("Missing/truncated Ledger; preserve original, do not repair in place")
    events, previous = [], "0" * 64
    for line in data.splitlines():
        event = json.loads(line)
        unsigned = {key: value for key, value in event.items() if key != "sha256"}
        if (event["previous_sha256"] != previous or digest(unsigned) != event["sha256"]
                or event["run_sha256"] != digest(run) or event["run_id"] != run["fixture"]["run_id"]
                or event["fixture_id"] != run["fixture"]["fixture_id"]):
            raise ValueError("Ledger hash/identity mismatch")
        previous = event["sha256"]
        events.append(event)
    intents, outcomes, ids = {}, {}, set()
    previous_utc, previous_mono = None, 0
    if events[0]["kind"] != "START":
        raise ValueError("Ledger START required")
    for index, event in enumerate(events):
        moment = utc_moment(event["at_utc"])
        monotonic = event["monotonic_ns"]
        event_id = str(uuid.UUID(event["event_id"]))
        if (event_id in ids or type(monotonic) is not int or monotonic <= 0 or monotonic < previous_mono
                or (previous_utc is not None and moment < previous_utc)):
            raise ValueError("Invalid event identity/clock/order")
        ids.add(event_id)
        previous_utc, previous_mono = moment, monotonic
        kind = event["kind"]
        if kind == "START" and index != 0:
            raise ValueError("Duplicate START")
        if kind == "END":
            ack_count = sum(e["kind"] == "ACK" for e in outcomes.values())
            if (index != len(events) - 1 or event["ack_count"] != ack_count
                    or event["status"] not in ("COMPLETE", "INCOMPLETE")
                    or (event["status"] == "COMPLETE" and ack_count != run["count"])):
                raise ValueError("Inconsistent END/ACK count")
        if kind in ("INTENT", "ACK", "UNKNOWN", "NOT_SENT"):
            sequence = event["sequence"]
            if type(sequence) is not int or not 1 <= sequence <= run["count"]:
                raise ValueError("Invalid sequence")
            expected = marker(run["fixture"], sequence)
            if event["request_id"] != expected["request_id"] or event["row"] != expected["row"]:
                raise ValueError("Ledger payload/identity mismatch")
            if kind == "INTENT":
                if (sequence in intents or sequence != len(intents) + 1
                        or (sequence > 1 and outcomes.get(sequence - 1, {}).get("kind") != "ACK")):
                    raise ValueError("Duplicate/noncontiguous INTENT")
                intents[sequence] = event
            else:
                if sequence not in intents or sequence in outcomes:
                    raise ValueError("Orphan/duplicate result")
                if kind == "ACK" and (event.get("commit_ack_token") != "LBT57_COMMIT_ACK_" + expected["request_id"]
                                      or event.get("server_success_ack_at_utc") is not None):
                    raise ValueError("ACK requires post-COMMIT evidence and client receipt clock")
                if kind == "ACK":
                    received = utc_moment(event["client_received_commit_ack_at_utc"])
                    received_mono = event["client_received_commit_ack_monotonic_ns"]
                    if (type(received_mono) is not int
                            or not intents[sequence]["monotonic_ns"] <= received_mono <= monotonic
                            or not utc_moment(intents[sequence]["at_utc"]) <= received <= moment):
                        raise ValueError("COMMIT ACK receipt clock/order invalid")
                outcomes[sequence] = event
        elif kind not in ("START", "END"):
            raise ValueError("Unknown event kind")
    return events, intents, outcomes


def utc_moment(value):
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None or moment.utcoffset().total_seconds() != 0:
        raise ValueError("UTC timezone required")
    return moment


class Psql:
    def __init__(self, executable, service, expected_host, database, user, revision, confirmation, local=False):
        self.local = local
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", service):
            raise ValueError("Service name only; credentials/DSN are not arguments")
        if not expected_host or (local and expected_host != "127.0.0.1"):
            raise ValueError("Direct expected host required; local test is loopback only")
        # Ignore ambient password, options, alternate hosts, and DSN variables.
        self.env = {k: v for k, v in os.environ.items()
                    if not k.upper().startswith(("PG", "LABBIT_DATABASE_DSN"))}
        for key in ("PGSERVICEFILE", "PGPASSFILE", "PGSSLROOTCERT"):
            if os.environ.get(key):
                self.env[key] = os.environ[key]
        if not self.env.get("PGSERVICEFILE") or not Path(self.env["PGSERVICEFILE"]).is_file():
            raise ValueError("Private PGSERVICEFILE required")
        connection = f"service={service} connect_timeout=5 application_name=LBT57-dr-ledger"
        if local:
            connection += " sslmode=disable host=127.0.0.1"
        else:
            ca = self.env.get("PGSSLROOTCERT", "")
            if not ca or not Path(ca).is_file():
                raise ValueError("Verified RDS CA file required")
            escaped = ca.replace("\\", "\\\\").replace("'", "\\'")
            connection += f" sslmode=verify-full sslrootcert='{escaped}'"
        self.env.update(PGCLIENTENCODING="UTF8", LC_MESSAGES="C")
        self.command = [str(executable), "-X", "-qAt", "-w", "-d", connection, "-v", "ON_ERROR_STOP=1",
                        "-v", "VERBOSITY=sqlstate"]
        for key, value in {"expected_host": expected_host, "expected_database": database,
                           "expected_user": user, "confirmed_app_revision": revision,
                           "confirm": confirmation}.items():
            self.command += ["-v", key + "=" + value]
        self.target_sha256 = digest({"host": expected_host, "database": database, "user": user})

    def execute(self, sql, token=None, timeout=45):
        """Never persist arbitrary psql stdout/stderr; capture only our protocol records."""
        records, process, reader = [], None, None
        messages = queue.Queue()
        try:
            with tempfile.TemporaryDirectory(prefix="lbt57-ledger-sql-") as folder:
                path = Path(folder) / "command.sql"
                path.write_text(sql, encoding="utf-8")
                # stderr is discarded: provider diagnostics can contain credentials/row values.
                process = subprocess.Popen([*self.command, "-f", str(path)], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                    env=self.env, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

                def drain():
                    try:
                        for line in process.stdout:
                            messages.put((line.strip(), utc(), time.monotonic_ns()))
                    finally:
                        messages.put(None)

                reader = threading.Thread(target=drain, daemon=True)
                reader.start()
                deadline, ended = time.monotonic() + timeout, False
                while not ended:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired("psql (redacted)", timeout)
                    try:
                        item = messages.get(timeout=remaining)
                    except queue.Empty:
                        raise subprocess.TimeoutExpired("psql (redacted)", timeout) from None
                    if item is None:
                        ended = True
                    elif item[0] == token or item[0].startswith(("LBT57_SNAPSHOT_", "LBT57_BASELINE_")):
                        records.append(item)
                code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
                return {"started": True, "exit": code, "records": records, "error": None}
        except (OSError, subprocess.TimeoutExpired) as error:
            return {"started": process is not None, "exit": None, "records": records,
                    "error": type(error).__name__}
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)
                if reader is not None:
                    reader.join(timeout=5)
                process.stdout.close()


def sql_start(document, action, read_only=False):
    return ("\\set ON_ERROR_STOP on\n\\set VERBOSITY sqlstate\nSET statement_timeout='30s';\n"
            + ("" if read_only else f"SELECT pg_catalog.pg_advisory_lock({synthetic.MIGRATION_LOCK});\n")
            + synthetic.common(document, "ledger_" + action, read_only))


def marker_sql(run, sequence):
    document = json.loads(json.dumps(run["fixture"]))
    for prior in range(1, sequence):
        document["rows"]["classes"].append(marker(document, prior)["row"])
    row = marker(document, sequence)
    sql = sql_start(document, "write") + synthetic.comparison()
    sql += ("INSERT INTO public.classes(id,organization_id,name,created_at) VALUES("
            + ",".join(synthetic.literal(str(v)) for v in row["row"].values()) + ");\nCOMMIT;\n")
    # Reached only when ON_ERROR_STOP has accepted the COMMIT protocol response.
    return sql + "\\echo LBT57_COMMIT_ACK_" + row["request_id"] + "\n"


def write(run_dir, client):
    directory = Path(run_dir)
    run = load_run(directory)
    if not client.local and run["fixture"].get("backend_digest") is None:
        raise ValueError("Attach the received deployment image digest to the fixture before live writes")
    with exclusive(directory):
        # Single-use segment; no restart/blind retry, including after local disk failure.
        output = directory / "write"
        output.mkdir(exist_ok=False)
        events = Events(output / "events.jsonl", run)
        status, completed, process_failed = "INCOMPLETE", 0, False
        deadline = time.monotonic() + run["max_duration_seconds"]
        try:
            events.append("START", target_sha256=client.target_sha256)
            previous_utc = datetime.now(timezone.utc)
            for sequence in range(1, run["count"] + 1):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                now = datetime.now(timezone.utc)
                if now < previous_utc:
                    raise ValueError("UTC clock moved backwards; stop and preserve incomplete run")
                previous_utc = now
                request = marker(run["fixture"], sequence)
                # No database contact until the exact request is durably recorded.
                events.append("INTENT", **request)
                token = "LBT57_COMMIT_ACK_" + request["request_id"]
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    events.append("NOT_SENT", **request, error_kind="ElapsedLimit", psql_exit=None)
                    break
                result = client.execute(marker_sql(run, sequence), token=token, timeout=min(45, remaining))
                acks = [record for record in result["records"] if record[0] == token]
                if len(acks) == 1:
                    events.append("ACK", **request, commit_ack_token=token,
                                  client_received_commit_ack_at_utc=acks[0][1],
                                  client_received_commit_ack_monotonic_ns=acks[0][2],
                                  server_success_ack_at_utc=None, psql_exit=result["exit"])
                    completed += 1
                    if result["exit"] != 0 or result["error"]:
                        process_failed = True
                        break  # ACK is true, but subsequent process failure stops further writes.
                else:
                    events.append("UNKNOWN" if result["started"] else "NOT_SENT", **request,
                                  error_kind=result["error"], psql_exit=result["exit"])
                    break
                if sequence < run["count"]:
                    time.sleep(max(0, min(run["interval_seconds"], deadline - time.monotonic())))
            status = "COMPLETE" if completed == run["count"] and not process_failed else "INCOMPLETE"
            events.append("END", status=status, ack_count=completed)
            save(output / "result.json", {"status": status, "ack_count": completed,
                 "run_sha256": digest(run), "events_sha256": hashlib.sha256((output / "events.jsonl").read_bytes()).hexdigest(),
                 "rpo_seconds": None, "original_data_rpo": "NOT_MEASURED"})
        finally:
            events.close()
        return status


def snapshot_sql(run):
    document = run["fixture"]
    fields = ",".join("t." + name for name in synthetic.TABLES["classes"])
    ids = ",".join(synthetic.literal(marker(document, i)["request_id"]) + "::uuid"
                   for i in range(1, run["count"] + 1))
    org = synthetic.literal(document["fixture_id"]) + "::uuid"
    baseline_class = synthetic.literal(document["rows"]["classes"][0]["id"]) + "::uuid"
    # Return only synthetic marker columns; no auth/provider/product payload.
    sql = sql_start(document, "snapshot", True)
    # Same transaction snapshot includes baseline tenant rows; marker presence must
    # not weaken the old verifier or mask missing/changed baseline data.
    baseline = synthetic.snapshot().removeprefix("SELECT ").removesuffix(";\n")
    sql += "SELECT 'LBT57_BASELINE_' || (" + baseline + ")::text;\n"
    sql += f"""
SELECT 'LBT57_SNAPSHOT_' || jsonb_build_object(
 'run_id', {synthetic.literal(document['run_id'])}, 'fixture_id', {org},
 'server_observed_at_utc', clock_timestamp(), 'in_recovery', pg_is_in_recovery(),
 'flush_lsn', CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn()::text END,
 'replay_lsn', pg_last_wal_replay_lsn()::text,
 'last_replay_transaction_at_utc', pg_last_xact_replay_timestamp(),
 'schema_migrations', (SELECT jsonb_agg(to_jsonb(m) ORDER BY version) FROM
    (SELECT version,name,checksum FROM public.labbit_schema_migrations) m),
 'rows', (SELECT coalesce(jsonb_agg(to_jsonb(a) ORDER BY id),'[]'::jsonb) FROM
    (SELECT {fields} FROM public.classes t WHERE
      (t.organization_id={org} AND t.id <> {baseline_class}) OR t.id IN ({ids})) a))::text;
COMMIT;
"""
    return sql


def take_snapshot(run_dir, client, output, region):
    if region not in ("ap-northeast-1", "ap-northeast-2", "ap-northeast-3", "LOCAL_ONLY"):
        raise ValueError("Explicit recovery region required")
    run = load_run(run_dir)
    result = client.execute(snapshot_sql(run))
    lines = [r for r in result["records"] if r[0].startswith("LBT57_SNAPSHOT_")]
    baselines = [r for r in result["records"] if r[0].startswith("LBT57_BASELINE_")]
    if result["exit"] != 0 or result["error"] or len(lines) != 1 or len(baselines) != 1:
        raise ValueError("Snapshot failed; no zero-row/PASS evidence produced")
    document = json.loads(lines[0][0].removeprefix("LBT57_SNAPSHOT_"))
    document["baseline_rows"] = json.loads(baselines[0][0].removeprefix("LBT57_BASELINE_"))["rows"]
    document.update(run_sha256=digest(run), region=region, client_received_at_utc=lines[0][1],
                    target_sha256=client.target_sha256, original_data_rpo="NOT_MEASURED")
    save(output, document)
    return document


def normalized_row(row):
    if set(row) != set(synthetic.TABLES["classes"]):
        raise ValueError("Unexpected marker fields")
    value = dict(row)
    moment = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("Marker timestamp timezone missing")
    value["created_at"] = moment.astimezone(timezone.utc).isoformat()
    return value


def normalized_baseline(rows, document, count):
    result = {}
    marker_ids = {marker(document, i)["request_id"] for i in range(1, count + 1)}
    for table, columns in synthetic.TABLES.items():
        values = []
        for raw in rows[table]:
            if set(raw) != set(columns):
                raise ValueError("Unexpected baseline fields")
            if table == "classes" and raw["id"] in marker_ids:
                continue
            row = dict(raw)
            for key, kind in columns.items():
                if kind == "timestamptz" and row[key] is not None:
                    moment = datetime.fromisoformat(row[key].replace("Z", "+00:00"))
                    if moment.tzinfo is None:
                        raise ValueError("Baseline timestamp timezone missing")
                    row[key] = moment.astimezone(timezone.utc).isoformat()
            values.append(row)
        result[table] = sorted(values, key=canonical)
    return result


def collection_complete(run_dir, run, events, outcomes):
    count = sum(event["kind"] == "ACK" for event in outcomes.values())
    if not events or events[-1]["kind"] != "END" or events[-1].get("status") != "COMPLETE" or count != run["count"]:
        return False
    result_path = Path(run_dir) / "write/result.json"
    if not result_path.is_file():
        return False
    collection = json.loads(result_path.read_text(encoding="utf-8"))
    return collection == {"status": "COMPLETE", "ack_count": count, "run_sha256": digest(run),
        "events_sha256": hashlib.sha256((Path(run_dir) / "write/events.jsonl").read_bytes()).hexdigest(),
        "rpo_seconds": None, "original_data_rpo": "NOT_MEASURED"}


def compare(run_dir, snapshot_path):
    run = load_run(run_dir)
    events, intents, outcomes = read_events(Path(run_dir) / "write/events.jsonl", run)
    snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    if (snapshot["run_sha256"] != digest(run) or snapshot["run_id"] != run["fixture"]["run_id"]
            or snapshot["fixture_id"] != run["fixture"]["fixture_id"]
            or snapshot["schema_migrations"] != sorted(run["fixture"]["migrations"], key=lambda m: m["version"])):
        raise ValueError("Snapshot identity/schema baseline mismatch")
    rows = [normalized_row(row) for row in snapshot["rows"]]
    baseline_matches = normalized_baseline(snapshot["baseline_rows"], run["fixture"], run["count"]) == normalized_baseline(
        run["fixture"]["rows"], run["fixture"], run["count"])
    counts = Counter(row["id"] for row in rows)
    actual = {row["id"]: row for row in rows}
    acks = {seq: event for seq, event in outcomes.items() if event["kind"] == "ACK"}
    missing, mismatches, recovered = [], [], []
    for seq, event in acks.items():
        request_id = event["request_id"]
        if request_id not in actual:
            missing.append(seq)
        elif counts[request_id] != 1 or actual[request_id] != normalized_row(event["row"]):
            mismatches.append(seq)
        else:
            recovered.append(seq)
    known = {event["request_id"] for event in intents.values()}
    unknown = [seq for seq in intents if seq not in outcomes or outcomes[seq]["kind"] == "UNKNOWN"]
    observed_unknown = [seq for seq in unknown if intents[seq]["request_id"] in actual]
    # UNKNOWN remains UNKNOWN even if a committed row can now be observed.
    prefix = 0
    while prefix + 1 in recovered:
        prefix += 1
    complete = collection_complete(run_dir, run, events, outcomes)
    duplicates = sorted(key for key, number in counts.items() if number > 1)
    unexpected = sorted(set(actual) - known)
    result = {"run_id": run["fixture"]["run_id"], "fixture_id": run["fixture"]["fixture_id"],
        "compared_at_utc": utc(), "recovery_region": snapshot["region"],
        "recovery_observed_at_utc": snapshot["server_observed_at_utc"],
        "ack_count": len(acks), "last_success_ack_sequence": max(acks, default=None),
        "last_success_ack": acks[max(acks)] if acks else None,
        "last_contiguous_recovered_sequence": prefix, "highest_recovered_sequence": max(recovered, default=None),
        "missing_ack_sequences": sorted(missing), "mismatched_ack_sequences": sorted(mismatches),
        "duplicate_ids": duplicates, "unexpected_ids": unexpected,
        "unknown_sequences": unknown, "committed_observed_not_ack_sequences": observed_unknown,
        "ledger_complete": complete, "baseline_matches": baseline_matches,
        "marker_consistency": "MATCH" if complete and baseline_matches and not (
            missing or mismatches or duplicates or unexpected or unknown) else "HOLD",
        "rpo_seconds": None, "rpo_verdict": "NOT_CALCULATED_REQUIRES_FAULT_CLOCK_LINEAGE_AND_DRILL_REVIEW",
        "original_data_rpo": "NOT_MEASURED", "single_writer": "NOT_VERIFIED",
        "clock_evidence": run["clock_evidence"], "wal": {key: snapshot[key] for key in (
            "flush_lsn", "replay_lsn", "last_replay_transaction_at_utc", "in_recovery")}}
    return result


def cleanup_sql(run_dir):
    """Only attempted marker IDs, after exact payload check; unrelated rows untouched."""
    run = load_run(run_dir)
    _, intents, _ = read_events(Path(run_dir) / "write/events.jsonl", run)
    if not intents:
        raise ValueError("No attempted markers")
    rows = [event["row"] for event in intents.values()]
    payload = synthetic.literal(canonical(rows))
    expected = f"SELECT * FROM jsonb_to_recordset({payload}::jsonb) AS e(id uuid,organization_id uuid,name text,created_at timestamptz)"
    return sql_start(run["fixture"], "cleanup") + f"""
DO $check$ BEGIN
 IF EXISTS (WITH expected AS ({expected}), actual AS
   (SELECT t.id,t.organization_id,t.name,t.created_at FROM public.classes t WHERE t.id IN (SELECT id FROM expected))
   SELECT 1 FROM actual a WHERE NOT EXISTS (SELECT 1 FROM expected e WHERE e=a)) THEN
   RAISE EXCEPTION 'Marker payload drift: cleanup refused' USING ERRCODE='22000';
 END IF;
END $check$;
WITH expected AS ({expected}) DELETE FROM public.classes t WHERE t.id IN (SELECT id FROM expected);
COMMIT;
\\echo LBT57_MARKER_CLEANUP_COMMITTED
"""


def inventory(directory):
    directory = Path(directory)
    def reject_link(path):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
            raise ValueError("Evidence symlinks/junctions/reparse points refused")

    reject_link(directory)
    files = {}
    def walk_error(error):
        raise error
    # Reject directory reparse points BEFORE traversal (rglob may follow Junctions).
    for folder, directories, names in os.walk(directory, topdown=True, followlinks=False, onerror=walk_error):
        for name in directories:
            reject_link(Path(folder) / name)
        for name in names:
            path = Path(folder) / name
            reject_link(path)
            if name == ".collector.lock":
                raise ValueError("Collector active/stale lock; preserve original and resolve before sealing")
            if not path.is_file():
                raise ValueError("Evidence regular files only")
            files[path.relative_to(directory).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def seal(directory, output):
    """Hash originals, including failed runs. No upload/ACL/signature is implied."""
    directory, output = Path(directory).absolute(), Path(output).resolve()
    if directory.resolve() == output or directory.resolve() in output.parents:
        raise ValueError("Seal manifest must be outside collected directory")
    run = load_run(directory)
    complete, validation = False, "VALID"
    try:
        events, _, outcomes = read_events(directory / "write/events.jsonl", run)
        complete = collection_complete(directory, run, events, outcomes)
    except (ValueError, KeyError, TypeError, OSError) as error:
        validation = type(error).__name__
    files = inventory(directory)
    result = {"run_id": run["fixture"]["run_id"], "sealed_at_utc": utc(), "files": files,
              "collection_status": "COMPLETE" if complete else "INCOMPLETE", "ledger_validation": validation,
              "owner": run["owner"], "verifier": run["verifier"], "second_verification": "PENDING",
              "shared_storage_root": None, "acl_verified": False, "external_upload_verified": False,
              "rpo_seconds": None, "original_data_rpo": "NOT_MEASURED"}
    save(output, result)
    return result


def verify_seal(directory, manifest):
    document = json.loads(Path(manifest).read_text(encoding="utf-8"))
    if document["files"] != inventory(Path(directory).absolute()):
        raise ValueError("Evidence missing/extra/changed files; preserve both copies")
    run = load_run(directory)
    if document["run_id"] != run["fixture"]["run_id"]:
        raise ValueError("Evidence run identity mismatch")
    return {"run_id": document["run_id"], "files_match": True, "verified_at_utc": utc(),
            "collection_status": document["collection_status"], "acl_verified": False,
            "second_verification": "PENDING", "rpo_seconds": None}


def save_verification(directory, manifest, output):
    directory, destination = Path(directory).absolute(), Path(output).resolve()
    if directory.resolve() == destination or directory.resolve() in destination.parents:
        raise ValueError("Verification output must be outside immutable evidence directory")
    save(output, verify_seal(directory, manifest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prep = commands.add_parser("prepare", help="Offline only: prepare bounded candidate and evidence folder")
    prep.add_argument("--fixture-manifest", type=Path, required=True)
    prep.add_argument("--output", type=Path, required=True)
    prep.add_argument("--count", type=int, default=10)
    prep.add_argument("--interval-seconds", type=float, default=1)
    prep.add_argument("--max-duration-seconds", type=int, default=60)
    prep.add_argument("--owner", default="seobin")
    prep.add_argument("--verifier", default="heechul")
    for name in ("write", "snapshot", "cleanup-sql", "compare", "seal", "verify-seal"):
        command = commands.add_parser(name)
        command.add_argument("--run-dir", type=Path, required=True)
        if name != "write":
            command.add_argument("--output", type=Path, required=True)
        if name in ("write", "snapshot"):
            command.add_argument("--psql", type=Path, required=True)
            command.add_argument("--service", required=True)
            command.add_argument("--expected-host", required=True)
            command.add_argument("--expected-database", required=True)
            command.add_argument("--expected-user", required=True)
            command.add_argument("--confirmed-app-revision", required=True)
            command.add_argument("--confirm", required=True)
        if name == "snapshot":
            command.add_argument("--region", required=True)
        if name == "compare":
            command.add_argument("--snapshot", type=Path, required=True)
        if name == "verify-seal":
            command.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.fixture_manifest, args.output, args.count, args.interval_seconds, args.owner, args.verifier,
                    args.max_duration_seconds)
        elif args.action in ("write", "snapshot"):
            client = Psql(args.psql, args.service, args.expected_host, args.expected_database, args.expected_user,
                          args.confirmed_app_revision, args.confirm)
            if args.action == "write":
                if write(args.run_dir, client) != "COMPLETE":
                    raise ValueError("Collection incomplete; reconcile UNKNOWN before another run")
            else:
                take_snapshot(args.run_dir, client, args.output, args.region)
        elif args.action == "cleanup-sql":
            # Offline generation only. Running this SQL is an explicit separate operator action.
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(cleanup_sql(args.run_dir))
        elif args.action == "compare":
            result = compare(args.run_dir, args.snapshot)
            save(args.output, result)
            if result["marker_consistency"] != "MATCH":
                parser.exit(2, "Marker comparison HOLD; see structured evidence (no numeric RPO verdict).\n")
        elif args.action == "seal":
            seal(args.run_dir, args.output)
        elif args.action == "verify-seal":
            save_verification(args.run_dir, args.manifest, args.output)
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as error:
        parser.exit(1, f"Ledger stopped ({type(error).__name__}); preserve evidence; no automatic retry.\n")
    print(json.dumps({"action": args.action, "rpo_seconds": None, "original_data_rpo": "NOT_MEASURED"}))


if __name__ == "__main__":
    main()
