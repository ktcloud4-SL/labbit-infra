"""Generate an offline app-schema fixture package; never connects to a database.

Execution is a separate operator step after migration and target verification.
Only Python's standard library and read-only local Git commands are used.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid

import dr_product_baseline as product


TABLES = {
    "organizations": {"id": "uuid", "name": "text", "created_at": "timestamptz"},
    "users": {"id": "uuid", "organization_id": "uuid", "organization_role": "text",
              "created_at": "timestamptz", "disabled_at": "timestamptz"},
    "classes": {"id": "uuid", "organization_id": "uuid", "name": "text", "created_at": "timestamptz"},
    "class_memberships": {"organization_id": "uuid", "class_id": "uuid", "user_id": "uuid",
                          "role": "text", "created_at": "timestamptz"},
}
# internal/postgres/migrate.go: 0x6c61_6262_6974_6d67 ("labbitmg").
MIGRATION_LOCK = 0x6C61626269746D67


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def migration_baseline(app_root):
    revision = git(app_root, "rev-parse", "HEAD").decode().strip()
    names = git(app_root, "ls-tree", "--name-only", "HEAD", "db/migrations/").decode().splitlines()
    paths = sorted(p for p in names if p.endswith(".sql"))
    if not paths:
        raise ValueError("No committed app migrations found")
    disk_paths = {p.relative_to(app_root).as_posix() for p in (app_root / "db/migrations").glob("*.sql")}
    if disk_paths != set(paths):
        raise ValueError("App SQL file set must match committed migrations")
    result = []
    versions = set()
    for path in paths:
        name = Path(path).name
        match = re.fullmatch(r"([0-9]+)_[a-z0-9_]+\.sql", name)
        if not match or not 0 < int(match[1]) < 2**63 or int(match[1]) in versions:
            raise ValueError("Invalid or duplicate migration version: " + name)
        versions.add(int(match[1]))
        # Linux image embeds committed bytes. Do not hash Windows autocrlf checkout bytes.
        content = git(app_root, "show", "HEAD:" + path)
        if (app_root / path).read_bytes().replace(b"\r\n", b"\n") != content.replace(b"\r\n", b"\n"):
            raise ValueError("App SQL contents differ from committed migrations: " + name)
        result.append({"version": int(match[1]), "name": name,
                       "checksum": hashlib.sha256(content).hexdigest()})
    return revision, sorted(result, key=lambda row: row["version"])


def fixture(run_id, students, fixture_time):
    run = uuid.UUID(run_id)
    if run.int == 0 or not 1 <= students <= 100:
        raise ValueError("Nonzero run UUID and 1..100 students required")
    moment = datetime.fromisoformat(fixture_time.replace("Z", "+00:00"))
    if moment.tzinfo is None or moment.utcoffset().total_seconds() != 0:
        raise ValueError("fixture-time must include UTC offset Z or +00:00")
    timestamp = moment.astimezone(timezone.utc).isoformat()
    key = lambda label: str(uuid.uuid5(run, "LBT57_SYNTHETIC/" + label))
    organization, classroom = key("organization"), key("class")
    people = [key("instructor")] + [key(f"student/{i}") for i in range(1, students + 1)]
    rows = {
        "organizations": [{"id": organization, "name": f"LBT57_SYNTHETIC_{run}", "created_at": timestamp}],
        "users": [{"id": person, "organization_id": organization, "organization_role": "MEMBER",
                   "created_at": timestamp, "disabled_at": None} for person in people],
        "classes": [{"id": classroom, "organization_id": organization,
                     "name": f"LBT57_SYNTHETIC_CLASS_{run}", "created_at": timestamp}],
        "class_memberships": [{"organization_id": organization, "class_id": classroom,
                               "user_id": person, "role": "INSTRUCTOR" if i == 0 else "STUDENT",
                               "created_at": timestamp} for i, person in enumerate(people)],
    }
    return {"run_id": str(run), "fixture_id": organization, "rows": rows,
            "synthetic_only": True, "original_data_rpo": "NOT_MEASURED",
            "scope": "DB_BASE_RELATIONS_ONLY_NO_AUTH_OR_PROVIDER_OPERATIONS",
            "counts": {table: len(values) for table, values in rows.items()}}


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def expected(table):
    types = ", ".join(f"{name} {kind}" for name, kind in TABLES[table].items())
    return ("SELECT * FROM jsonb_to_recordset(current_setting('lbt57.fixture')::jsonb"
            f" -> 'rows' -> '{table}') AS expected({types})")


def owned(table):
    org = "(current_setting('lbt57.fixture')::jsonb ->> 'fixture_id')::uuid"
    if table == "organizations":
        return f"t.id = {org}"
    extra = "t.id IN (SELECT id FROM expected)" if table != "class_memberships" else (
        "t.class_id IN (SELECT class_id FROM expected) OR t.user_id IN (SELECT user_id FROM expected)")
    return f"(t.organization_id = {org} OR {extra})"


def comparison():
    checks = []
    for table, columns in TABLES.items():
        fields = ", ".join("t." + name for name in columns)
        checks.append(f"""
    IF EXISTS (WITH expected AS ({expected(table)}),
        actual AS (SELECT {fields} FROM public.{table} t WHERE {owned(table)}),
        differences AS ((SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
            UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected))
        SELECT 1 FROM differences) THEN
        RAISE EXCEPTION 'Fixture mismatch: {table}' USING ERRCODE = '22000';
    END IF;""")
    return "DO $check$ BEGIN\n" + "\n".join(checks) + "\nEND $check$;\n"


def common(document, action, read_only=False):
    payload = json.dumps(document, ensure_ascii=True, separators=(",", ":"))
    return f"""\nBEGIN ISOLATION LEVEL REPEATABLE READ {'READ ONLY' if read_only else 'READ WRITE'};
SET LOCAL search_path = pg_catalog;
SET LOCAL timezone = 'UTC';
SET LOCAL standard_conforming_strings = on;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
SELECT set_config('lbt57.fixture', {literal(payload)}, true);
SELECT set_config('lbt57.target', json_build_object(
    'database', :'expected_database', 'host', :'expected_host', 'connected_host', :'HOST',
    'user', :'expected_user', 'confirm', :'confirm', 'revision', :'confirmed_app_revision')::text, true);
DO $guard$
DECLARE target jsonb := current_setting('lbt57.target')::jsonb;
BEGIN
    IF current_database() <> target ->> 'database' OR current_user <> target ->> 'user'
       OR coalesce(target ->> 'host', '') = '' OR target ->> 'host' <> target ->> 'connected_host'
       OR target ->> 'confirm' <> 'LBT57_SYNTHETIC_{action.upper()}'
       OR target ->> 'revision' <> '{document['app_revision']}' THEN
        RAISE EXCEPTION 'Target, baseline, or explicit synthetic confirmation mismatch' USING ERRCODE = '22023';
    END IF;
    {'IF pg_is_in_recovery() THEN RAISE EXCEPTION \'Source writer required\' USING ERRCODE = \'25006\'; END IF;' if not read_only else ''}
END $guard$;
{'' if read_only else 'LOCK TABLE public.organizations, public.users, public.classes, public.class_memberships IN SHARE ROW EXCLUSIVE MODE;'}
DO $migration$
BEGIN
    IF EXISTS (WITH expected AS (
        SELECT * FROM jsonb_to_recordset(current_setting('lbt57.fixture')::jsonb -> 'migrations')
            AS e(version bigint, name text, checksum text)),
        actual AS (SELECT version, name, checksum FROM public.labbit_schema_migrations),
        differences AS ((SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
            UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected))
        SELECT 1 FROM differences) THEN
        RAISE EXCEPTION 'Exact migration baseline mismatch' USING ERRCODE = '22000';
    END IF;
END $migration$;
"""


def snapshot():
    parts = []
    for table, columns in TABLES.items():
        fields = ", ".join("t." + name for name in columns)
        parts.append(f"'{table}', (WITH expected AS ({expected(table)}) "
                     f"SELECT coalesce(jsonb_agg(to_jsonb(a) ORDER BY to_jsonb(a)::text), '[]'::jsonb) "
                     f"FROM (SELECT {fields} FROM public.{table} t WHERE {owned(table)}) a)")
    return ("SELECT jsonb_build_object('kind', 'PERSISTED_FIXTURE_READBACK', "
            "'run_id', current_setting('lbt57.fixture')::jsonb ->> 'run_id', "
            "'observed_at_utc', clock_timestamp(), 'in_recovery', pg_is_in_recovery(), "
            "'original_data_rpo', 'NOT_MEASURED', 'rows', jsonb_build_object(" + ",\n".join(parts) + "));\n")


def sql_package(document, action):
    header = ("-- Generated synthetic fixture. See aws-osaka-synthetic-data.md before execution.\n"
              "\\set ON_ERROR_STOP on\n\\set VERBOSITY sqlstate\n"
              "SET statement_timeout = '30s';\n"
              # Acquire before BEGIN: a waiter must not pin a stale RR snapshot.
              f"SELECT pg_catalog.pg_advisory_lock({MIGRATION_LOCK});\n")
    sql = header + common(document, action, read_only=action == "verify")
    if action == "seed":
        for table, columns in TABLES.items():
            sql += f"INSERT INTO public.{table} ({', '.join(columns)}) {expected(table)};\n"
        sql += comparison() + "COMMIT;\n"
        # Separate snapshot proves visibility after COMMIT, not merely INSERT/RETURNING.
        sql += common(document, action, read_only=True) + comparison() + snapshot() + "COMMIT;\n"
    elif action == "verify":
        sql += comparison() + snapshot() + "COMMIT;\n"
    elif action == "cleanup":
        sql += comparison()
        for table in reversed(TABLES):
            sql += (f"WITH expected AS ({expected(table)}) DELETE FROM public.{table} t "
                    f"WHERE {owned(table)};\n")
        sql += "COMMIT;\n"
    else:
        raise ValueError("Unknown action")
    return sql + f"SELECT pg_catalog.pg_advisory_unlock({MIGRATION_LOCK});\n"


def generate(app_root, output, run_id, students, fixture_time, backend_digest=None, product_baseline=None):
    candidate, baseline_sha = product.load(product_baseline) if product_baseline is not None else (None, None)
    if candidate is not None:
        if backend_digest is not None and backend_digest != candidate["backend_digest"]:
            raise ValueError("Explicit Backend digest differs from the product candidate")
        backend_digest = candidate["backend_digest"]
    if backend_digest and not re.fullmatch(r"ghcr\.io/ktcloud4-sl/backend@sha256:[0-9a-f]{64}", backend_digest):
        raise ValueError("Expected immutable ghcr.io/ktcloud4-sl/backend@sha256:<64 hex>")
    document = fixture(run_id, students, fixture_time)
    document["app_revision"], document["migrations"] = migration_baseline(app_root)
    if candidate is not None:
        product.match(candidate, document["app_revision"], backend_digest, document["migrations"])
        document["product_baseline_sha256"] = baseline_sha
    document.update(backend_digest=backend_digest, baseline_status="CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE")
    files = {action + ".sql": sql_package(document, action).encode("utf-8")
             for action in ("seed", "verify", "cleanup")}
    document["sql_sha256"] = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    files["manifest.json"] = (json.dumps(document, indent=2) + "\n").encode("utf-8")
    # Never overwrite an existing run's evidence or mix partially different generations.
    output.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        with (output / name).open("xb") as stream:
            stream.write(content)
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--students", type=int, default=3)
    parser.add_argument("--fixture-time", default=datetime.now(timezone.utc).isoformat())
    parser.add_argument("--backend-digest")
    parser.add_argument("--product-baseline", type=Path,
                        help="Bind App checkout and digest to the reviewed candidate; required for deployment Jobs")
    args = parser.parse_args()
    try:
        document = generate(args.app_root, args.output, args.run_id, args.students,
                            args.fixture_time, args.backend_digest, args.product_baseline)
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Generation failed ({type(error).__name__}); output is not execution evidence.\n")
    print(json.dumps({"output": str(args.output), "run_id": document["run_id"],
                      "counts": document["counts"], "database_contacted": False,
                      "baseline_status": document["baseline_status"]}))


if __name__ == "__main__":
    main()
