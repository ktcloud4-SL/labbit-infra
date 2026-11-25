"""Offline submitted-evidence consistency only. No AWS or recovery authority."""
from pathlib import Path
from datetime import datetime
import hashlib
import json

ROOT = Path(__file__).resolve().parent
CHECKS = []
PHASES = ("pre-activation", "post-activation", "post-cleanup")
PREFIX = "s3://labbit-osaka-dr-evidence-299311846289-trial01/"
UNVERIFIED = {"REQUIRED_SETTINGS", "RUNTIME_PROVENANCE", "SERVICE_FUNCTIONS", "SINGLE_WRITER"}


def check(condition, label):
    CHECKS.append(label)
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads((ROOT / path).read_bytes())


def time(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    check(result.tzinfo is not None, "timestamp has timezone")
    return result


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verify():
    CHECKS.clear()
    summary = read("trial-summary.json")
    anchors, executions = [], {}
    for phase, expected_lag in zip(PHASES, (101, 221, 41)):
        req = read(phase + "/request.json")
        inp = read(phase + "/delivery.json")
        idx = read(phase + "/artifact-index.json")
        check(len(idx) == 12 and len({x["key"] for x in idx}) == 12, phase + " exact objects")
        objects = {}
        for row in idx:
            path = (ROOT / row["local_path"]).resolve()
            check(path.is_relative_to(ROOT), "local path stays inside bundle")
            raw = path.read_bytes()
            check(len(raw) == row["bytes"] and digest(raw) == row["sha256"], row["key"] + " bytes/SHA")
            check(row["sse"] == "AES256" and row["version_id"] not in (None, "", "null"), row["key"] + " version/SSE")
            objects[PREFIX + row["key"]] = (row, raw, json.loads(raw))

        def referenced(ref):
            row, raw, value = objects[ref["ref"]]
            check(ref["sha256"] == digest(raw), "reference hash " + row["key"])
            return value

        check(req["trial"]["phase"] == phase and req["trial"]["run_ids"][phase] == req["run_id"], "phase RUN binding")
        check(len(set(req["trial"]["run_ids"].values())) == 3, "three independent RUNs")
        check(req["trial"]["trial_id"] == summary["trial_id"], "common trial")
        check(req["replica_policy"] == {"max_lag_seconds": 15, "max_observation_age_seconds": 180}, "unchanged lag policy")
        check(req["max_age_seconds"] == 300 and req["mode"] == "READ_ONLY", "read only/TTL")
        check(inp == referenced(req["delivery_input"]), "input bytes resolved")
        check(all(inp[k] == req[k] for k in ("run_id", "target", "trial", "plan_ref")), "input context")
        check(inp["activation_profile"] == ("pinned-replica-override" if phase == "post-activation" else "git-source"), "phase profile")
        check(inp["target"]["stage"] == ("active" if phase == "post-activation" else "prepared"), "target stage")
        check(len(inp["checks"]) == 14 and all(x["status"] == "PASS" for x in inp["checks"][:10]), "ten scoped metadata passes")
        check({x["check_id"] for x in inp["checks"][10:]} == UNVERIFIED and all(x["status"] == "NOT_VERIFIED" for x in inp["checks"][10:]), "four remain unverified")
        manifest = next(v[2] for k, v in objects.items() if k.endswith("/" + req["run_id"] + "/manifest.json"))
        check(manifest["target"] == req["target"] and manifest["trial"] == req["trial"], "manifest context")
        check(manifest["extensions"]["plan_ref"] == req["plan_ref"], "manifest plan")
        anchor = referenced(manifest["trial_evidence"])
        anchor_row = objects[manifest["trial_evidence"]["ref"]][0]
        anchors.append((anchor_row["version_id"], anchor_row["sha256"]))
        check(anchor["target_identity"] == {k: v for k, v in req["target"].items() if k != "stage"}, "anchor target without stage")
        check(anchor["run_ids"] == req["trial"]["run_ids"] and anchor["activation_replicas"] == {"backend": 1, "web": 1}, "anchor plan binding")
        ex = read(phase + "/execution.json")
        check(ex["status"] == "SUCCEEDED" and json.loads(ex["input"]) == req, "execution input and completion")
        output = json.loads(ex["output"])
        report = referenced({"ref": output["summary"]["report_ref"], "sha256": output["summary"]["report_sha256"]})
        check(output["summary"]["report"] == report, "execution output equals pinned report")
        check(report["run_id"] == req["run_id"] and report["contract_issues"] == [], "finalize RUN/contract")
        check(report["execution_gate"] == "HOLD" and report["recovery_authorized"] is False and report["cloud_verified"] is False, "finalize authority unchanged")
        check({x["check_id"]: x["status"] for x in report["checks"]} == {"TARGET_IDENTITY": "PASS", "OSAKA_REPLICA_METADATA": "FAIL", "DELIVERY_CONFIG": "NOT_VERIFIED"}, "actual fail retained")
        reviewed = time(report["reviewed_at_utc"])
        for result in report["checks"]:
            evidence = objects[PREFIX + "precheck/trial01/" + req["run_id"] + "/evidence/" + result["check_id"] + ".json"]
            check(result["declared_evidence_sha256"] == digest(evidence[1]), "check declared evidence bytes")
            check(evidence[2]["run_id"] == req["run_id"] and evidence[2]["target"] == req["target"], "check evidence target")
            age = (reviewed - time(result["observed_at_utc"])).total_seconds()
            check(0 <= age <= (180 if result["check_id"] == "OSAKA_REPLICA_METADATA" else 300), "finalize observation TTL")
        replica = next(v[2] for k, v in objects.items() if k.endswith("/evidence/OSAKA_REPLICA_METADATA.json"))
        metric = replica["observations"]["cloudwatch"]["data"]
        check(metric["value"] == expected_lag and metric["value"] > 15, "observed lag exceeds candidate policy")
        phase_ev = report["phase_evidence"]
        check(phase_ev["trial"] == req["trial"] and referenced(phase_ev["input_evidence"]) == inp, "Finalize phase evidence")
        check({x["check_id"] for x in phase_ev["required_unverified_checks"]} == UNVERIFIED and all(x["status"] == "NOT_VERIFIED" for x in phase_ev["required_unverified_checks"]), "Finalize four reasons")
        check(all(phase_ev[k] is False for k in ("provider_provenance_verified", "cleanup_ownership_verified", "cross_phase_order_verified")), "no false attestations")
        hist = read(phase + "/history.json")
        check(hist["pagination_complete"] and hist["events"][-1]["type"] == "ExecutionSucceeded", "history complete")
        executions[phase] = ex
    check(len(set(anchors)) == 1, "same anchor bytes/version across phases")
    started = read("activation/started.json")
    cleanup = read("activation/cleanup.json")
    check(time(executions["pre-activation"]["stopDate"]) < time(started["started_at_utc"]), "pre run completed before activation")
    check(time(executions["post-activation"]["stopDate"]) < time(cleanup["started_at_utc"]), "active run completed before cleanup")
    check(cleanup["restored_app_absence"] and not cleanup["remaining_resources"] and not cleanup["remaining_pod_names"], "app cleanup absent")
    check(len(cleanup["deleted"]) == 9, "only nine app-owned objects removed")
    observation = read("activation/latest-observation.json")
    app_uids = {("Application", x["name"], x["uid"]) for x in started["applications"]}
    resource_uids = {(x["kind"], x["name"], x["uid"]) for x in observation["resources"]}
    check(len(app_uids) == 2 and {x[1] for x in app_uids} == {"backend", "web"}, "two started application identities")
    check(len(resource_uids) == 7 and all(x["namespace"] == "labbit" for x in observation["resources"]), "seven observed labbit resources")
    expected_inventory = {(x["kind"], x["name"]) for x in read("activation/plan.json")["inventory"]}
    check({(k, n) for k, n, uid in resource_uids} == expected_inventory, "observed inventory equals reviewed plan")
    check({(x["kind"], x["name"], x["uid"]) for x in cleanup["deleted"]} == app_uids | resource_uids, "app cleanup UID inventory")
    check(len(cleanup["resource_receipts"]) == 7 and {(x["kind"], x["name"], x["uid"]) for x in cleanup["resource_receipts"]} == resource_uids, "cleanup resource receipt UID inventory")
    reg = read("activation/credential-registration.json")
    deleted = read("activation/credential-cleanup.json")
    check(deleted["state"] == "DELETED_VERIFIED" and len(reg["created"]) == 2, "two credentials deleted verified")
    check({x["uid"] for x in reg["created"]} == {x["uid"] for x in deleted["entries"] if x["state"] == "DELETED"}, "credential UID ownership")
    check(time(deleted["completed_at_utc"]) < time(read("post-cleanup/delivery.json")["queries"][0]["observed_at_utc"]), "cleanup credentials precede fresh collection")
    baseline = read("activation/post-cleanup-baseline.json")
    check(baseline["shared_spc_uid_unchanged"] and baseline["applications_absent"] and baseline["app_resources_absent"] and baseline["external_routes_absent"], "restored baseline with shared SPC")
    check(baseline["image_pull_secret_metadata_present"] is False and baseline["argo_repository_credential_secret_names"] == [], "trial credential absence")
    check(all(x["expected_sha256_match"] for x in read("deployment/lambda-configurations.json")), "four deployed ZIP hashes")
    check(len(read("deployment/runtime-source-match.json")) == 12 and all(x["equal"] for x in read("deployment/runtime-source-match.json")), "runtime source unchanged")
    check(read("deployment/bucket-notifications.json") == {}, "no bucket-trigger notification")
    acceptance = read("../2026-11-18-LBT-60-stage2a-accepted/acceptance.json")
    check(acceptance["current_stage2a06"] == "ACCEPTED_SCOPED" and acceptance["reviewed_head"] == summary["tested_source"], "2A accepted at tested HEAD")
    check(summary["qa_acceptance"] == "PENDING" and summary["stage2b_independent_reader"] == "NOT_VERIFIED", "separate independent QA")
    return {"status": "PASS", "scope": "OFFLINE_SUBMITTED_ARTIFACT_CONSISTENCY_ONLY", "checks_passed": len(CHECKS), "aws_calls": 0, "execution_gate": "HOLD", "recovery_authorized": False, "cloud_verified": False}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
