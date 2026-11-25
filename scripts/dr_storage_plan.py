#!/usr/bin/env python3
"""Local proposal/request inspection only; never authenticate or authorize."""
import argparse
import json
import re
import sys

import dr_storage_probe as probe
from dr_storage_verify import Rejected, read_local, require, strict_json

DECISIONS = (
    "approved_bucket_and_owner_account", "exact_prefix_and_new_trial_id",
    "storage_protection_level_and_policy", "writer_reader_verifier_principal_arns",
    "independent_reader_outside_seoul_execution_path", "retention_cleanup_owner_and_deadline",
    "cost_ceiling_currency_and_measurement_method", "change_plan_and_creation_policy_approval_reference",
    "write_and_negative_test_approval_reference",
)
DESIGN_ONLY = {
    "encryption_mode_sse_s3_or_sse_kms": "SSE-S3_DESIGN_SELECTED_DEPLOYMENT_UNVERIFIED",
    "exact_kms_key_arn_and_key_policy_if_selected": "NOT_APPLICABLE_TO_SELECTED_SSE_S3_SCOPE",
}
# Only selected proposal invariants; this is not a full policy or approval evaluator.
POLICY = {
    "storage.storage_class": "STANDARD", "storage.default_encryption": "SSE-S3",
    "storage.s3_algorithm": "AES256", "storage.new_dedicated_bucket": True,
    "storage.new_customer_managed_kms_key": False, "storage.public_access_block_all_four": True,
    "storage.object_ownership": "BucketOwnerEnforced", "storage.tls_required": True,
    "storage.versioning": True, "storage.object_lock": False,
    "storage.worm_or_admin_tamper_proof_claim": False, "storage.force_destroy": False,
    "access.writer_and_qa_reader_separate": True, "access.scope": "EXACT_NEW_TRIAL_PREFIX_ONLY",
    "access.qa_version_pinned_readback": True, "access.runtime_delete_or_admin_permissions": False,
    "access.wildcard_or_account_root_trust": False, "access.new_slack_secret_or_secret_value_access": False,
    "retention.original_minimum_days": 30, "retention.pending_review_interval_days": 7,
    "retention.cloudwatch_log_days": 7, "retention.qa_pending_blocks_cleanup": True,
    "retention.automatic_expiration": False,
    "retention.minimum_clock": "LATEST_OBJECT_VERSION_CREATION_IN_CLOSED_TRIAL",
    "budget.currency": "USD", "budget.monthly_management_ceiling": 5,
    "budget.scope": "DEDICATED_2A_AND_2B_TRIAL_RESOURCES_ONLY",
    "budget.hard_billing_cap": False, "budget.automatic_destructive_budget_action": False,
    "budget.new_budget_sns_or_tag_activation_in_this_change": False,
}


def at(value, path):
    for key in path.split("."):
        value = value.get(key) if isinstance(value, dict) else None
    return value


def equal(value, expected):
    return type(value) is type(expected) and value == expected


def reference_state(value):
    """Presence only: values never become proof, and are never echoed/resolved."""
    if value is None:
        return "MISSING"
    require(isinstance(value, str) and 0 < len(value) <= 1024 and value == value.strip()
            and not any(ord(c) < 32 or ord(c) == 127 for c in value), "INVALID_DECISION_REFERENCE")
    if value.upper() in {"TBD", "TODO", "PENDING", "NOT_VERIFIED", "N/A", "NONE", "NULL"} or any(c in value for c in "<>*"):
        return "UNRESOLVED_PLACEHOLDER"
    return "RECORDED_NOT_AUTHENTICATED"


def inspect(plan_raw, expected_plan_sha256, request_raw=None, expected_source_commit=None):
    """Return safe metadata without reading referenced approval documents."""
    report = {"schema_version": "labbit.dr.storage-plan-inspection.v1-proposal",
              "scope": "OFFLINE_PROPOSAL_INPUTS_ONLY_NOT_EXECUTION_READINESS",
              "status": "NOT_VERIFIED", "reason_code": "HUMAN_AND_CLOUD_REVIEW_REQUIRED",
              "execution_gate": "HOLD", "recovery_authorized": False, "execution_authorized": False,
              "approval_verified": False, "cloud_verified": False, "independent_qa_verified": False,
              "remaining_not_verified": list(probe.UNVERIFIED), "plan_sha256": None,
              "request_sha256": None, "static_checks": [], "decision_references": [],
              "request_binding": "NOT_PROVIDED"}
    def checked(name, value, code):
        require(value, code)
        report["static_checks"].append({"id": name, "status": "PASS"})
    try:
        require(type(plan_raw) is bytes and 0 < len(plan_raw) <= probe.MAX_BYTES, "PLAN_SIZE_INVALID")
        require(isinstance(expected_plan_sha256, str) and re.fullmatch(r"[a-f0-9]{64}", expected_plan_sha256), "EXTERNAL_PLAN_SHA_REQUIRED")
        report["plan_sha256"] = probe.digest(plan_raw)
        checked("EXACT_PLAN_BYTES", report["plan_sha256"] == expected_plan_sha256, "PLAN_SHA_MISMATCH")
        plan = strict_json(plan_raw)
        markers = {"schema_version": "labbit.dr.stage2b-storage.v1-proposal",
                   "kind": "REVIEW_PACKET_NOT_EXECUTABLE_OR_APPROVAL",
                   "decision_status": "USER_SELECTED_DESIGN_ONLY_NOT_DEPLOYMENT_AUTHORIZATION",
                   "scope": "DEDICATED_OSAKA_EVIDENCE_STORAGE_ACCESS_AND_INTEGRITY_TRIAL_ONLY",
                   "independent_qa_acceptance": "PENDING_HEECHEOL", "execution_gate": "HOLD",
                   "remaining_not_verified": probe.UNVERIFIED}
        checked("PROPOSAL_MARKERS", all(equal(plan.get(k), v) for k, v in markers.items()), "PROPOSAL_BOUNDARY_CHANGED")
        checked("EXECUTION_DISABLED", all(plan.get(k) is False for k in
                ("recovery_authorized", "provision_resources", "execute_storage_writes", "execute_delete_or_failure_injection")), "EXECUTION_SWITCH_CHANGED")
        baseline = plan.get("baseline")
        checked("TARGET_BASELINE", isinstance(baseline, dict) and baseline.get("account_id") == probe.ACCOUNT
                and baseline.get("region") == "ap-northeast-3" and baseline.get("synthetic_data_only") is True
                and baseline.get("slack_sender_delivery_remains_disabled") is True, "TARGET_OR_SCOPE_CHANGED")
        design = plan.get("selected_design")
        checked("SELECTED_DESIGN", all(equal(at(design, key), value) for key, value in POLICY.items()), "SELECTED_DESIGN_CHANGED")
        decisions = plan.get("required_decisions_before_any_write")
        checked("DECISION_FIELD_SET", isinstance(decisions, dict) and set(decisions) == set(DECISIONS) | set(DESIGN_ONLY), "DECISION_FIELDS_CHANGED")
        checked("DESIGN_ONLY_NOT_APPROVAL", all(decisions[k] == v for k, v in DESIGN_ONLY.items()), "ENCRYPTION_SCOPE_CHANGED")
        for name in DECISIONS:
            report["decision_references"].append({"field": "required_decisions_before_any_write." + name,
                                                  "state": reference_state(decisions[name])})
        name = "selected_design.proposed_responsibilities_not_team_acceptance.team_acceptance_reference"
        report["decision_references"].append({"field": name, "state": reference_state(at(plan, name))})
        trial = baseline.get("trial_id")
        prefix = baseline.get("candidate_prefix")
        require(trial is None or isinstance(trial, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", trial), "INVALID_PLAN_TRIAL")
        if trial is None:
            require(prefix == "dr-precheck/storage-trial/<new-trial-id>", "UNRESOLVED_PREFIX_CHANGED")
            report["target_input_state"] = "TRIAL_AND_PREFIX_UNRESOLVED"
        else:
            checked("EXACT_TRIAL_PREFIX", prefix in (f"dr-precheck/storage-trial/{trial}", f"dr-precheck/storage-trial/{trial}/"), "TRIAL_PREFIX_MISMATCH")
            report["target_input_state"] = "RECORDED_NOT_AUTHENTICATED"
        if request_raw is not None:
            require(type(request_raw) is bytes and 0 < len(request_raw) <= probe.MAX_BYTES, "REQUEST_SIZE_INVALID")
            require(isinstance(expected_source_commit, str) and re.fullmatch(r"[a-f0-9]{40}", expected_source_commit), "EXPECTED_SOURCE_REQUIRED")
            report["request_sha256"] = probe.digest(request_raw)
            request = probe.validate(strict_json(request_raw))
            checked("REQUEST_PLAN_BYTES", request["plan_sha256"] == report["plan_sha256"], "REQUEST_PLAN_SHA_MISMATCH")
            checked("REQUEST_SOURCE_LABEL", request["source_commit"] == expected_source_commit, "REQUEST_SOURCE_MISMATCH")
            checked("REQUEST_CANDIDATE_BUCKET", request["bucket"] == at(design, "storage.candidate_bucket_name"), "REQUEST_BUCKET_MISMATCH")
            if trial is None:
                report["request_binding"] = "PLAN_TRIAL_UNRESOLVED"
            else:
                checked("REQUEST_TRIAL", request["trial_id"] == trial, "REQUEST_TRIAL_MISMATCH")
                report["request_binding"] = "STATIC_FIELDS_MATCH_NOT_APPROVAL"
        else:
            require(expected_source_commit is None, "REQUEST_REQUIRED_WITH_SOURCE")
        states = report["decision_references"]
        report["reference_counts"] = {state: sum(item["state"] == state for item in states) for state in
                                      ("MISSING", "UNRESOLVED_PLACEHOLDER", "RECORDED_NOT_AUTHENTICATED")}
    except (Rejected, ValueError) as error:
        code = str(error)
        # JSON parser messages/raw fields and local paths are never returned.
        report.update(status="FAIL", reason_code=code if re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", code) else "INVALID_INPUT")
    except Exception:
        report.update(status="FAIL", reason_code="INSPECTION_FAILED")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--request")
    parser.add_argument("--expected-source-commit")
    args = parser.parse_args(argv)
    try:
        result = inspect(read_local(args.plan), args.plan_sha256, read_local(args.request) if args.request else None, args.expected_source_commit)
    except Exception:
        result = inspect(b"", args.plan_sha256)
        result["reason_code"] = "LOCAL_INPUT_READ_FAILED"
    print(json.dumps(result, sort_keys=True))
    # Exit0 means a coherent proposal was inspected, never permission to execute.
    return 2 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
