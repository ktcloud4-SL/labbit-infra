#!/usr/bin/env python3
"""Read-only verifier for the v1 synthetic storage handoff; never contacts AWS."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import stat
import sys

import dr_storage_probe as contract

ROOT = Path(__file__).resolve().parents[1]
FILES = {"artifact-index.json", "request.json", "fixture.json", "plan.json", "rehearsal.json"}
SOURCES = {"scripts/dr_storage_probe.py", "scripts/dr_storage_trial.py"}
# Versioned expectations, independent of the bundle's own expected/matches fields.
CASES = [
    ("new-object", "PASS", "CREATED_VERIFIED", "BYTES_AND_VERSION_OBSERVED", "ACCEPTED_RESPONSE", [("PutObject", "RESPONSE_RECEIVED"), ("GetObject", "RESPONSE_RECEIVED")]),
    ("duplicate-identical", "PASS", "EXISTING_IDENTICAL", "BYTES_AND_VERSION_OBSERVED", "PRECONDITION_FAILED", [("PutObject", "PRECONDITION_FAILED"), ("GetObject", "RESPONSE_RECEIVED")]),
    ("different-bytes-conflict", "FAIL", "CONFLICT", "EXISTING_CONTENT_CONFLICT", "PRECONDITION_FAILED", [("PutObject", "PRECONDITION_FAILED"), ("GetObject", "RESPONSE_RECEIVED")]),
    ("qa-version-pinned", "PASS", "VERSION_VERIFIED", "PINNED_BYTES_MATCH", "NOT_ATTEMPTED", [("GetObjectVersion", "RESPONSE_RECEIVED")]),
    ("put-denied", "NOT_VERIFIED", "NOT_VERIFIED", "ACCESS_DENIED", "UNKNOWN", [("PutObject", "ACCESS_DENIED")]),
    ("put-409", "NOT_VERIFIED", "NOT_VERIFIED", "CONCURRENT_CHANGE", "UNKNOWN", [("PutObject", "CONCURRENT_CHANGE")]),
    ("put-timeout_before_commit", "NOT_VERIFIED", "NOT_VERIFIED", "REQUEST_FAILED", "UNKNOWN", [("PutObject", "REQUEST_FAILED")]),
    ("put-missing_version", "NOT_VERIFIED", "NOT_VERIFIED", "VERSION_REQUIRED", "ACCEPTED_RESPONSE", [("PutObject", "RESPONSE_RECEIVED")]),
    ("committed-response-lost", "NOT_VERIFIED", "NOT_VERIFIED", "REQUEST_FAILED", "UNKNOWN", [("PutObject", "REQUEST_FAILED")]),
    ("observe-after-response-lost", "NOT_VERIFIED", "MATCH_OBSERVED_REVIEW_REQUIRED", "PREVIOUS_WRITE_OUTCOME_NOT_PROVEN", "NOT_ATTEMPTED", [("GetObject", "RESPONSE_RECEIVED")]),
    ("read-corrupt", "FAIL", "MISMATCH", "CONTENT_MISMATCH", "NOT_ATTEMPTED", [("GetObjectVersion", "RESPONSE_RECEIVED")]),
    ("read-wrong_encryption", "FAIL", "MISMATCH", "ENCRYPTION_MISMATCH", "NOT_ATTEMPTED", [("GetObjectVersion", "RESPONSE_RECEIVED")]),
]


class Rejected(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise Rejected(code)


def safe_path(path):
    text = str(path)
    require(not text.startswith(("\\\\", "//")) and len(text) <= 4096, "LOCAL_PATH_REQUIRED")
    target = Path(os.path.abspath(text))
    for item in (target, *target.parents):
        info = item.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "LINK_OR_REPARSE_REJECTED")
    return target


def read_local(path):
    path = safe_path(path)
    before = path.stat()
    require(stat.S_ISREG(before.st_mode), "REGULAR_FILE_REQUIRED")
    require(0 < before.st_size <= contract.MAX_BYTES, "FILE_SIZE_INVALID")
    with path.open("rb") as handle:
        current = os.fstat(handle.fileno())
        require(stat.S_ISREG(current.st_mode) and (current.st_dev, current.st_ino) == (before.st_dev, before.st_ino), "FILE_CHANGED")
        value = handle.read(contract.MAX_BYTES + 1)
    require(0 < len(value) <= contract.MAX_BYTES and len(value) == before.st_size, "FILE_SIZE_INVALID")
    return value


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "DUPLICATE_JSON_KEY")
            result[key] = value
        return result
    def nonfinite(_):
        raise Rejected("NONFINITE_JSON")
    value = json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)
    require(isinstance(value, dict), "JSON_OBJECT_REQUIRED")
    return value


def utc(value):
    require(isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)", value)), "INVALID_UTC")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def held(value):
    require(value.get("execution_gate") == "HOLD" and value.get("recovery_authorized") is False
            and value.get("cloud_verified") is False and value.get("independent_qa_verified") is False
            and value.get("remaining_not_verified") == contract.UNVERIFIED, "SAFETY_BOUNDARY_CHANGED")


def entries(rows, expected):
    require(isinstance(rows, list) and len(rows) == len(expected), "INDEX_ENTRIES_INVALID")
    result = {}
    for item in rows:
        require(isinstance(item, dict) and item.get("path") in expected and item["path"] not in result, "INDEX_ENTRIES_INVALID")
        require(isinstance(item.get("sha256"), str) and bool(re.fullmatch(r"[0-9a-f]{64}", item["sha256"])), "INDEX_SHA_INVALID")
        result[item["path"]] = item
    require(set(result) == expected, "INDEX_ENTRIES_INVALID")
    return result


def inspect(bundle, index_sha256, expected_source_commit):
    require(isinstance(index_sha256, str) and bool(re.fullmatch(r"[a-f0-9]{64}", index_sha256)), "TRUSTED_INDEX_SHA_REQUIRED")
    require(isinstance(expected_source_commit, str) and bool(re.fullmatch(r"[a-f0-9]{40}", expected_source_commit)), "EXPECTED_SOURCE_REQUIRED")
    folder = safe_path(bundle)
    require(folder.is_dir() and {p.name for p in folder.iterdir()} == FILES, "EXACT_BUNDLE_FILES_REQUIRED")
    index_raw = read_local(folder / "artifact-index.json")
    require(contract.digest(index_raw) == index_sha256, "TRUSTED_INDEX_SHA_MISMATCH")
    index = strict_json(index_raw)
    require(index.get("schema_version") == "labbit.dr.storage-rehearsal-index.v1" and index.get("mode") == "SIMULATION_ONLY"
            and index.get("source_commit") == expected_source_commit, "INDEX_BINDING_MISMATCH")
    artifacts = entries(index.get("artifacts"), FILES - {"artifact-index.json"})
    sources = entries(index.get("tool_sources"), SOURCES)
    for name, item in sources.items():
        require(contract.digest(read_local(ROOT / name)) == item["sha256"], "TOOL_SOURCE_MISMATCH")
    data, raw = {}, {}
    for name, item in artifacts.items():
        raw[name] = read_local(folder / name)
        require(type(item.get("bytes")) is int and len(raw[name]) == item["bytes"]
                and contract.digest(raw[name]) == item["sha256"], "ARTIFACT_HASH_OR_SIZE_MISMATCH")
        data[name] = strict_json(raw[name])
    request = contract.validate(data["request.json"])
    require(request["source_commit"] == expected_source_commit and request["plan_sha256"] == contract.digest(raw["plan.json"]), "REQUEST_BINDING_MISMATCH")
    require(raw["fixture.json"] == contract.fixture(request), "FIXTURE_BINDING_MISMATCH")
    plan = data["plan.json"]
    require(plan.get("kind") == "REVIEW_PACKET_NOT_EXECUTABLE_OR_APPROVAL" and plan.get("execution_gate") == "HOLD"
            and all(plan.get(k) is False for k in ("recovery_authorized", "provision_resources", "execute_storage_writes", "execute_delete_or_failure_injection")), "ENABLED_OR_INVALID_PLAN")
    result = data["rehearsal.json"]
    held(result)
    require(result.get("schema_version") == "labbit.dr.storage-rehearsal.v1" and result.get("mode") == "SIMULATION_ONLY"
            and result.get("synthetic") is True and result.get("all_cases_match") is True, "INVALID_REHEARSAL")
    cases = result.get("cases")
    require(isinstance(cases, list) and len(cases) == len(CASES), "CASE_SET_MISMATCH")
    attempts, previous_end, receipts = set(), None, {}
    for case, expected in zip(cases, CASES):
        name, status, outcome, reason, write, calls = expected
        require(isinstance(case, dict) and case.get("case_id") == name and case.get("matches_expected") is True
                and case.get("expected") == {"status": status, "outcome": outcome}, "CASE_EXPECTATION_MISMATCH")
        receipt = case.get("receipt")
        require(isinstance(receipt, dict), "RECEIPT_REQUIRED")
        held(receipt)
        require(receipt.get("schema_version") == "labbit.dr.storage-probe-receipt.v1" and receipt.get("verification_scope") == "INJECTED_CLIENT_ONLY"
                and receipt.get("synthetic_data") is True, "RECEIPT_SCOPE_MISMATCH")
        operation = "OBSERVE_ONLY" if name == "observe-after-response-lost" else "VERIFY_PINNED" if name.startswith("read-") or name == "qa-version-pinned" else "CREATE_AND_READBACK"
        require(receipt.get("operation") == operation and (receipt.get("status"), receipt.get("outcome"), receipt.get("reason_code"), receipt.get("write_outcome")) == (status, outcome, reason, write), "RECEIPT_RESULT_MISMATCH")
        variant = "conflict" if name == "different-bytes-conflict" else "baseline"
        require(receipt.get("binding") == contract.binding(request, variant)
                and type(receipt["binding"].get("fixture_bytes")) is int, "RECEIPT_BINDING_MISMATCH")
        require(receipt.get("body_close_failed", False) is False, "BODY_CLOSE_NOT_CONFIRMED")
        attempt = receipt.get("attempt_id")
        require(isinstance(attempt, str) and bool(re.fullmatch(r"[a-f0-9]{32}", attempt)) and attempt not in attempts, "ATTEMPT_ID_INVALID_OR_DUPLICATE")
        attempts.add(attempt)
        start, end = utc(receipt.get("started_at_utc")), utc(receipt.get("completed_at_utc"))
        require(start <= end and (previous_end is None or previous_end <= start), "OBSERVATION_ORDER_INVALID")
        previous_end = end
        events = receipt.get("calls")
        require(isinstance(events, list) and len(events) == len(calls), "API_SEQUENCE_MISMATCH")
        for event, pair in zip(events, calls):
            require(isinstance(event, dict) and (event.get("api"), event.get("safe_result")) == pair, "API_SEQUENCE_MISMATCH")
            call_start, call_end = utc(event.get("started_at_utc")), utc(event.get("completed_at_utc"))
            require(start <= call_start <= call_end <= end, "OBSERVATION_ORDER_INVALID")
            start = call_end
            request_id = event.get("request_id")
            require((request_id is None and pair[1] == "REQUEST_FAILED") or
                    (isinstance(request_id, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id))), "REQUEST_ID_INVALID")
        receipts[name] = receipt
    first = receipts["new-object"]
    version = first.get("version_id")
    require(isinstance(version, str) and bool(re.fullmatch(r"mock-version-[1-9][0-9]*", version)), "MOCK_VERSION_REQUIRED")
    baseline_sha = contract.digest(raw["fixture.json"])
    for name in ("new-object", "duplicate-identical", "different-bytes-conflict", "qa-version-pinned", "observe-after-response-lost"):
        receipt = receipts[name]
        require(receipt.get("version_id") == version and receipt.get("readback_sha256") == baseline_sha
                and type(receipt.get("readback_bytes")) is int and receipt["readback_bytes"] == len(raw["fixture.json"])
                and receipt.get("observed_encryption") == "AES256", "VERSION_OR_READBACK_MISMATCH")
    for name in ("put-denied", "put-409", "put-timeout_before_commit", "put-missing_version", "committed-response-lost"):
        require(receipts[name].get("version_id") is None and receipts[name].get("readback_sha256") is None, "UNPROVEN_READBACK_CLAIM")
    corrupt_sha = receipts["read-corrupt"].get("readback_sha256")
    corrupt_bytes = receipts["read-corrupt"].get("readback_bytes")
    require(receipts["read-corrupt"].get("version_id") == version and isinstance(corrupt_sha, str)
            and bool(re.fullmatch(r"[a-f0-9]{64}", corrupt_sha)) and corrupt_sha != baseline_sha
            and type(corrupt_bytes) is int and 0 < corrupt_bytes <= contract.MAX_BYTES
            and receipts["read-corrupt"].get("observed_encryption") == "AES256"
            and receipts["read-wrong_encryption"].get("version_id") == version
            and receipts["read-wrong_encryption"].get("readback_sha256") is None
            and "readback_bytes" not in receipts["read-wrong_encryption"]
            and "observed_encryption" not in receipts["read-wrong_encryption"], "NEGATIVE_READBACK_INVALID")
    inventory = result.get("main_fake_store_versions")
    require(isinstance(inventory, list) and len(inventory) == 1 and isinstance(inventory[0], dict)
            and type(inventory[0].get("bytes")) is int, "FAKE_INVENTORY_MISMATCH")
    require(inventory == [{"bucket": request["bucket"], "key": first["binding"]["key"],
            "version_id": version, "sha256": baseline_sha, "bytes": len(raw["fixture.json"])}], "FAKE_INVENTORY_MISMATCH")
    return len(cases)


def verify_bundle(bundle, index_sha256, expected_source_commit):
    report = {"schema_version": "labbit.dr.storage-rehearsal-verification.v1", "scope": "OFFLINE_PACKAGE_CONSISTENCY_ONLY",
              "status": "NOT_VERIFIED", "reason_code": "NOT_COMPLETED", "execution_gate": "HOLD", "recovery_authorized": False,
              "cloud_verified": False, "independent_qa_verified": False, "remaining_not_verified": list(contract.UNVERIFIED)}
    try:
        count = inspect(bundle, index_sha256, expected_source_commit)
    except Rejected as error:
        report.update(status="FAIL", reason_code=str(error))
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        report.update(reason_code="BUNDLE_UNREADABLE_OR_MALFORMED")
    else:
        report.update(status="PASS", reason_code="SYNTHETIC_PACKAGE_CONSISTENT", cases_checked=count,
                      index_sha256=index_sha256, source_commit_label=expected_source_commit)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--index-sha256", required=True)
    parser.add_argument("--expected-source-commit", required=True)
    args = parser.parse_args(argv)
    report = verify_bundle(args.bundle, args.index_sha256, args.expected_source_commit)
    print(json.dumps(report))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
