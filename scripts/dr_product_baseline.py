"""Offline equality checks against a reviewed deployment candidate, never approval."""
import hashlib
import json
from pathlib import Path
import re


DEFAULT_BASELINE = Path(__file__).resolve().parents[1] / "runbooks/inputs/seoul-dr-product-candidate.json"


def load(path):
    data = Path(path).read_bytes()
    document = json.loads(data)
    if not isinstance(document, dict):
        raise ValueError("Product candidate must be a JSON object")
    if (type(document.get("schema_version")) is not int or document["schema_version"] != 1
            or document.get("status") != "CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE"
            or document.get("execution_authorized") is not False
            or document.get("migration_command") != ["/app/labbit-migrate", "up"]
            or not isinstance(document.get("app_revision"), str)
            or not isinstance(document.get("backend_digest"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", document["app_revision"])
            or not re.fullmatch(r"ghcr\.io/ktcloud4-sl/backend@sha256:[0-9a-f]{64}",
                                document.get("backend_digest", ""))):
        raise ValueError("Invalid product candidate; this file cannot authorize execution")
    migrations = document.get("migrations")
    if not isinstance(migrations, list) or not migrations:
        raise ValueError("Nonempty exact migration set required")
    versions = []
    for item in migrations:
        if (not isinstance(item, dict) or set(item) != {"version", "name", "checksum"}
                or type(item["version"]) is not int or not 0 < item["version"] < 2**63
                or not isinstance(item["name"], str) or not isinstance(item["checksum"], str)
                or not re.fullmatch(r"[0-9]+_[a-z0-9_]+\.sql", item["name"])
                or int(item["name"].split("_")[0]) != item["version"]
                or not re.fullmatch(r"[0-9a-f]{64}", item["checksum"])):
            raise ValueError("Invalid candidate migration identity")
        versions.append(item["version"])
    if versions != sorted(set(versions)):
        raise ValueError("Candidate migrations must be unique and version ordered")
    return document, hashlib.sha256(data).hexdigest()


def match(candidate, app_revision, backend_digest, migrations):
    if (app_revision != candidate["app_revision"] or backend_digest != candidate["backend_digest"]
            or migrations != candidate["migrations"]):
        raise ValueError("App revision, Backend digest and complete migration set must match the product candidate")
