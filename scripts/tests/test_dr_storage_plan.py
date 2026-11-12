"""Offline proposal checks and hostile local input; no SDK or account calls."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import dr_storage_plan as tool
import dr_storage_probe as p

PLAN = ROOT / "runbooks/inputs/dr-stage2b-storage.plan.json"
SOURCE = "b" * 40


class StoragePlanTests(unittest.TestCase):
    def setUp(self):
        self.raw = PLAN.read_bytes()
        self.plan = json.loads(self.raw)

    def check(self, plan=None, *, request=None, expected_source=None, raw=None, trusted=None):
        value = raw if raw is not None else p.encoded(plan if plan is not None else self.plan)
        result = tool.inspect(value, trusted or p.digest(value), p.encoded(request) if request is not None else None, expected_source)
        self.assertEqual(result["execution_gate"], "HOLD")
        for key in ("recovery_authorized", "execution_authorized", "approval_verified", "cloud_verified", "independent_qa_verified"):
            self.assertIs(result[key], False)
        self.assertEqual(result["remaining_not_verified"], p.UNVERIFIED)
        self.assertNotIn("SIMULATED_PRIVATE", json.dumps(result))
        return result

    def resolved_target(self):
        self.plan["baseline"].update(trial_id="simulation-plan", candidate_prefix="dr-precheck/storage-trial/simulation-plan/")
        return {"schema_version": "labbit.dr.storage-probe-request.v1", "account_id": p.ACCOUNT,
                "region": "ap-northeast-3", "bucket": self.plan["selected_design"]["storage"]["candidate_bucket_name"],
                "trial_id": "simulation-plan", "run_id": "simulation-run", "source_commit": SOURCE,
                "plan_sha256": p.digest(p.encoded(self.plan))}

    def test_current_plan_lists_ten_missing_references_and_unresolved_target(self):
        result = self.check(raw=self.raw)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["reference_counts"], {"MISSING": 10, "UNRESOLVED_PLACEHOLDER": 0, "RECORDED_NOT_AUTHENTICATED": 0})
        self.assertEqual(result["target_input_state"], "TRIAL_AND_PREFIX_UNRESOLVED")
        self.assertEqual(len(result["static_checks"]), 7)

    def test_all_fields_recorded_never_becomes_approval_or_execution_readiness(self):
        for key in tool.DECISIONS:
            self.plan["required_decisions_before_any_write"][key] = "urn:simulation:SIMULATED_PRIVATE_reference"
        self.plan["selected_design"]["proposed_responsibilities_not_team_acceptance"]["team_acceptance_reference"] = "urn:simulation:SIMULATED_PRIVATE_team"
        result = self.check()
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["reference_counts"]["RECORDED_NOT_AUTHENTICATED"], 10)

    def test_exact_plan_bytes_are_pinned_not_parsed_json_equivalence(self):
        result = self.check(raw=self.raw + b"\n", trusted=p.digest(self.raw))
        self.assertEqual(result["reason_code"], "PLAN_SHA_MISMATCH")

    def test_request_plan_source_and_target_binding(self):
        request = self.resolved_target()
        result = self.check(request=request, expected_source=SOURCE)
        self.assertEqual(result["request_binding"], "STATIC_FIELDS_MATCH_NOT_APPROVAL")
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(result["request_sha256"], p.digest(p.encoded(request)))

    def test_request_cannot_resolve_unspecified_plan_trial(self):
        request = self.resolved_target()
        self.plan["baseline"].update(trial_id=None, candidate_prefix="dr-precheck/storage-trial/<new-trial-id>")
        request["plan_sha256"] = p.digest(p.encoded(self.plan))
        result = self.check(request=request, expected_source=SOURCE)
        self.assertEqual(result["request_binding"], "PLAN_TRIAL_UNRESOLVED")

    def test_request_changed_plan_source_bucket_or_trial_rejected(self):
        request = self.resolved_target()
        for key, bad, code in (("plan_sha256", "a"*64, "REQUEST_PLAN_SHA_MISMATCH"),
                               ("source_commit", "c"*40, "REQUEST_SOURCE_MISMATCH"),
                               ("bucket", request["bucket"]+"-other", "REQUEST_BUCKET_MISMATCH"),
                               ("trial_id", "other", "REQUEST_TRIAL_MISMATCH")):
            with self.subTest(key=key):
                self.assertEqual(self.check(request={**request, key: bad}, expected_source=SOURCE)["reason_code"], code)

    def test_disabled_switches_are_strict_false(self):
        for key in ("recovery_authorized", "provision_resources", "execute_storage_writes", "execute_delete_or_failure_injection"):
            for value in (True, 0, None, "false"):
                plan = copy.deepcopy(self.plan)
                plan[key] = value
                self.assertEqual(self.check(plan)["reason_code"], "EXECUTION_SWITCH_CHANGED")

    def test_selected_design_rejects_policy_drift_and_numeric_type_confusion(self):
        mutations = (("storage", "s3_algorithm", "aws:kms"), ("storage", "force_destroy", True),
                     ("storage", "public_access_block_all_four", 1), ("retention", "original_minimum_days", 30.0),
                     ("retention", "qa_pending_blocks_cleanup", False), ("budget", "monthly_management_ceiling", True),
                     ("budget", "monthly_management_ceiling", 5.0), ("budget", "hard_billing_cap", True),
                     ("access", "runtime_delete_or_admin_permissions", True))
        for section, key, bad in mutations:
            plan = copy.deepcopy(self.plan)
            plan["selected_design"][section][key] = bad
            self.assertEqual(self.check(plan)["reason_code"], "SELECTED_DESIGN_CHANGED")

    def test_proposal_markers_and_remaining_safety_conditions_cannot_be_upgraded(self):
        for key, value in (("kind", "EXECUTABLE"), ("execution_gate", "GO"), ("independent_qa_acceptance", "PASS"),
                           ("remaining_not_verified", []), ("decision_status", "APPROVED")):
            self.assertEqual(self.check({**self.plan, key: value})["reason_code"], "PROPOSAL_BOUNDARY_CHANGED")

    def test_missing_or_extra_required_decision_and_changed_kms_scope_rejected(self):
        for mutation, code in (("missing", "DECISION_FIELDS_CHANGED"), ("extra", "DECISION_FIELDS_CHANGED"), ("kms", "ENCRYPTION_SCOPE_CHANGED")):
            plan = copy.deepcopy(self.plan)
            fields = plan["required_decisions_before_any_write"]
            if mutation == "missing": del fields[tool.DECISIONS[0]]
            if mutation == "extra": fields["unexpected"] = None
            if mutation == "kms": fields["encryption_mode_sse_s3_or_sse_kms"] = "SSE-KMS"
            self.assertEqual(self.check(plan)["reason_code"], code)

    def test_placeholder_references_stay_unresolved(self):
        for value in ("TBD", "pending", "N/A", "<approval-ref>", "arn:*"):
            plan = copy.deepcopy(self.plan)
            plan["required_decisions_before_any_write"][tool.DECISIONS[0]] = value
            self.assertEqual(self.check(plan)["reference_counts"]["UNRESOLVED_PLACEHOLDER"], 1)

    def test_malformed_reference_has_safe_failure_without_echo(self):
        for value in (True, {}, [], "", " leading", "SIMULATED_PRIVATE\nINJECTION", "x"*1025):
            plan = copy.deepcopy(self.plan)
            plan["required_decisions_before_any_write"][tool.DECISIONS[0]] = value
            self.assertEqual(self.check(plan)["reason_code"], "INVALID_DECISION_REFERENCE")

    def test_trial_prefix_cannot_escape_or_change_trial(self):
        self.resolved_target()
        for bad in ("dr-precheck/storage-trial/other", "dr-precheck/storage-trial/simulation-plan/../", "s3://other"):
            plan = copy.deepcopy(self.plan)
            plan["baseline"]["candidate_prefix"] = bad
            self.assertEqual(self.check(plan)["reason_code"], "TRIAL_PREFIX_MISMATCH")
        self.plan["baseline"]["trial_id"] = "../escape"
        self.assertEqual(self.check()["reason_code"], "INVALID_PLAN_TRIAL")

    def test_strict_json_duplicates_nonfinite_invalid_and_oversize(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b'[]', b'{"SIMULATED_PRIVATE":', b"x"*(p.MAX_BYTES+1), b"", b'{"a":Infinity}'):
            self.assertEqual(self.check(raw=raw)["status"], "FAIL")

    def test_malformed_request_and_source_pin_requirements(self):
        request = self.resolved_target()
        self.assertEqual(self.check(request=request)["reason_code"], "EXPECTED_SOURCE_REQUIRED")
        self.assertEqual(self.check(expected_source=SOURCE)["reason_code"], "REQUEST_REQUIRED_WITH_SOURCE")
        self.assertEqual(self.check(request={**request, "credentials": "SIMULATED_PRIVATE"}, expected_source=SOURCE)["reason_code"], "INVALID_PROBE_REQUEST")

    def test_no_network_sdk_reference_resolution_or_file_mutation(self):
        before = PLAN.read_bytes()
        with patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")), patch.object(Path, "open", side_effect=AssertionError("NO_REFERENCE_RESOLUTION")):
            result = self.check(raw=self.raw)
        self.assertEqual(result["status"], "NOT_VERIFIED")
        self.assertEqual(before, PLAN.read_bytes())

    def test_cli_uses_standard_library_only_and_never_exposes_live_mode(self):
        command = [sys.executable, "-S", str(ROOT/"scripts/dr_storage_plan.py"), "--plan", str(PLAN), "--plan-sha256", p.digest(self.raw)]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "NOT_VERIFIED")
        result = subprocess.run(command + ["--live"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)

    def test_cli_read_errors_and_unc_paths_are_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory)/"SIMULATED_PRIVATE_MISSING.json"
            with patch.object(sys, "stdout") as out:
                self.assertEqual(tool.main(["--plan", str(missing), "--plan-sha256", "a"*64]), 2)
                self.assertNotIn("SIMULATED_PRIVATE", str(out.write.call_args_list))
        with patch.object(Path, "lstat", side_effect=AssertionError("NO_UNC_IO")):
            with patch.object(sys, "stdout"):
                self.assertEqual(tool.main(["--plan", "//host/share/file", "--plan-sha256", "a"*64]), 2)


if __name__ == "__main__":
    unittest.main()
