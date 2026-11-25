#!/usr/bin/env python3
"""Offline 2B rehearsal. Memory clients only; no AWS SDK, login, HTTP or live flag."""
import argparse
import io
import json
from pathlib import Path
import sys

import dr_storage_probe as probe

ROOT = Path(__file__).resolve().parents[1]


class FakeError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}, "ResponseMetadata": {"RequestId": "MOCK-ERROR"}}
        super().__init__("SIMULATED_PRIVATE_ERROR_MUST_NOT_ESCAPE")


class MemoryS3:
    """Limited request-shape fake, not an IAM evaluator or AWS implementation."""
    def __init__(self, *, role="writer", objects=None):
        self.role = role
        self.objects = objects if objects is not None else {}
        self.calls, self.bodies = [], []
        self.put_fault = self.get_fault = None

    def put_object(self, **kwargs):
        self.calls.append({"api": "PutObject", **{k: v for k, v in kwargs.items() if k != "Body"}})
        if self.role != "writer" or self.put_fault == "denied" or kwargs.get("ExpectedBucketOwner") != probe.ACCOUNT or kwargs.get("IfNoneMatch") != "*":
            raise FakeError("AccessDenied")
        if self.put_fault == "409":
            raise FakeError("ConditionalRequestConflict")
        if self.put_fault == "timeout_before_commit":
            raise TimeoutError("SIMULATED_PRIVATE_TIMEOUT")
        key = (kwargs["Bucket"], kwargs["Key"])
        if self.objects.get(key):
            raise FakeError("PreconditionFailed")
        version = "mock-version-1"
        self.objects[key] = [(version, kwargs["Body"])]
        if self.put_fault == "timeout_after_commit":
            raise TimeoutError("SIMULATED_PRIVATE_TIMEOUT")
        response = {"VersionId": version, "ServerSideEncryption": "AES256",
                    "ResponseMetadata": {"HTTPStatusCode": 200, "RequestId": "MOCK-PUT-1"}}
        if self.put_fault == "missing_version":
            response.pop("VersionId")
        return response

    def get_object(self, **kwargs):
        self.calls.append({"api": "GetObject", **kwargs})
        if self.get_fault == "denied" or kwargs.get("ExpectedBucketOwner") != probe.ACCOUNT:
            raise FakeError("AccessDenied")
        if self.role == "writer" and "VersionId" in kwargs:
            raise FakeError("AccessDenied")
        versions = self.objects.get((kwargs["Bucket"], kwargs["Key"]), [])
        matches = [v for v in versions if v[0] == kwargs["VersionId"]] if "VersionId" in kwargs else versions[-1:]
        if not matches or self.get_fault == "missing":
            raise FakeError("NoSuchVersion" if "VersionId" in kwargs else "NoSuchKey")
        version, raw = matches[-1]
        if self.get_fault == "corrupt":
            raw = b'{"synthetic_corruption": true}\n'
        if self.get_fault == "oversized":
            raw = b"x" * (probe.MAX_BYTES + 1)
        body = io.BytesIO(raw)
        self.bodies.append(body)
        response = {"VersionId": version, "Body": body, "ContentLength": len(raw), "ContentType": "application/json",
                    "ServerSideEncryption": "AES256", "ResponseMetadata": {"HTTPStatusCode": 200, "RequestId": "MOCK-GET-1"}}
        if self.get_fault == "wrong_version":
            response["VersionId"] = "mock-wrong-version"
        if self.get_fault == "wrong_encryption":
            response["ServerSideEncryption"] = "aws:kms"
        if self.get_fault == "missing_request_id":
            response["ResponseMetadata"].pop("RequestId")
        return response


def simulate(request):
    """Reviewed expectations are separate literals; unexpected outcomes fail rehearsal."""
    cases = []

    def case(name, receipt, expected):
        cases.append({"case_id": name, "expected": {"status": expected[0], "outcome": expected[1]},
                      "matches_expected": (receipt["status"], receipt["outcome"]) == expected, "receipt": receipt})

    store = MemoryS3()
    first = probe.create_and_verify(store, request)
    case("new-object", first, ("PASS", "CREATED_VERIFIED"))
    case("duplicate-identical", probe.create_and_verify(store, request), ("PASS", "EXISTING_IDENTICAL"))
    case("different-bytes-conflict", probe.create_and_verify(store, request, variant="conflict"), ("FAIL", "CONFLICT"))
    case("qa-version-pinned", probe.verify_pinned(MemoryS3(role="reader", objects=store.objects), request, first), ("PASS", "VERSION_VERIFIED"))
    for fault, expected in [("denied", ("NOT_VERIFIED", "NOT_VERIFIED")), ("409", ("NOT_VERIFIED", "NOT_VERIFIED")),
                            ("timeout_before_commit", ("NOT_VERIFIED", "NOT_VERIFIED")),
                            ("missing_version", ("NOT_VERIFIED", "NOT_VERIFIED"))]:
        isolated = MemoryS3()
        isolated.put_fault = fault
        case("put-" + fault, probe.create_and_verify(isolated, request), expected)
    uncertain = MemoryS3()
    uncertain.put_fault = "timeout_after_commit"
    case("committed-response-lost", probe.create_and_verify(uncertain, request), ("NOT_VERIFIED", "NOT_VERIFIED"))
    case("observe-after-response-lost", probe.observe_only(uncertain, request), ("NOT_VERIFIED", "MATCH_OBSERVED_REVIEW_REQUIRED"))
    for fault in ("corrupt", "wrong_encryption"):
        reader = MemoryS3(role="reader", objects=store.objects)
        reader.get_fault = fault
        case("read-" + fault, probe.verify_pinned(reader, request, first), ("FAIL", "MISMATCH"))
    # No version list proves absence of all historical versions. This is fake-state evidence only.
    versions = [{"bucket": b, "key": k, "version_id": v, "sha256": probe.digest(raw), "bytes": len(raw)}
                for (b, k), values in sorted(store.objects.items()) for v, raw in values]
    return {"schema_version": "labbit.dr.storage-rehearsal.v1", "mode": "SIMULATION_ONLY", "synthetic": True,
            "cloud_verified": False, "independent_qa_verified": False, "all_cases_match": all(c["matches_expected"] for c in cases),
            "cases": cases, "main_fake_store_versions": versions, "execution_gate": "HOLD", "recovery_authorized": False,
            "remaining_not_verified": list(probe.UNVERIFIED)}


def rehearse(output, source_commit, plan_path, *, trial_id="simulation-2b", run_id="simulation-run01"):
    with Path(plan_path).open("rb") as handle:
        plan_raw = handle.read(probe.MAX_BYTES + 1)
    if not 0 < len(plan_raw) <= probe.MAX_BYTES:
        raise ValueError("PLAN_SIZE_INVALID")
    plan = json.loads(plan_raw)
    if (not isinstance(plan, dict) or plan.get("kind") != "REVIEW_PACKET_NOT_EXECUTABLE_OR_APPROVAL"
            or plan.get("execution_gate") != "HOLD" or any(plan.get(k) is not False for k in
            ("recovery_authorized", "provision_resources", "execute_storage_writes", "execute_delete_or_failure_injection"))):
        raise ValueError("DISABLED_REVIEW_PLAN_REQUIRED")
    request = probe.validate({"schema_version": "labbit.dr.storage-probe-request.v1", "account_id": probe.ACCOUNT,
        "region": "ap-northeast-3", "bucket": "labbit-osaka-dr-evidence-299311846289-simulation",
        "trial_id": trial_id, "run_id": run_id, "plan_sha256": probe.digest(plan_raw), "source_commit": source_commit})
    result = simulate(request)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir(exist_ok=False)
    artifacts = {"request.json": probe.encoded(request), "fixture.json": probe.fixture(request),
                 "plan.json": plan_raw, "rehearsal.json": probe.encoded(result)}
    for name, raw in artifacts.items():
        with (output / name).open("xb") as handle:
            handle.write(raw)
    index = {"schema_version": "labbit.dr.storage-rehearsal-index.v1", "mode": "SIMULATION_ONLY",
             "tool_sources": [{"path": name, "sha256": probe.digest((ROOT / name).read_bytes())}
                              for name in ("scripts/dr_storage_probe.py", "scripts/dr_storage_trial.py")],
             "source_commit": source_commit, "artifacts": [{"path": name, "bytes": len(raw), "sha256": probe.digest(raw)}
                                                           for name, raw in sorted(artifacts.items())]}
    with (output / "artifact-index.json").open("xb") as handle:
        handle.write(probe.encoded(index))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--plan", type=Path, default=ROOT / "runbooks/inputs/dr-stage2b-storage.plan.json")
    parser.add_argument("--trial-id", default="simulation-2b")
    parser.add_argument("--run-id", default="simulation-run01")
    args = parser.parse_args(argv)
    try:
        result = rehearse(args.output, args.source_commit, args.plan, trial_id=args.trial_id, run_id=args.run_id)
    except (ValueError, OSError):
        print(json.dumps({"status": "REJECTED", "reason_code": "INPUT_OR_OUTPUT_REJECTED", "execution_gate": "HOLD"}), file=sys.stderr)
        return 2
    print(json.dumps({"mode": "SIMULATION_ONLY", "cases": len(result["cases"]), "all_cases_match": result["all_cases_match"],
                      "execution_gate": "HOLD", "cloud_verified": False}))
    return 0 if result["all_cases_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
