import copy
import unittest

from preflight_contract import CHECK_SOURCES, review

NOW = "2026-11-10T02:40:00Z"
TARGET = {
    "account_id": "000000000000",
    "region": "ap-northeast-3",
    "db_instance_id": "synthetic-osaka-replica",
    "eks_cluster_name": "synthetic-osaka-eks",
    "source_db_arn": "arn:aws:rds:ap-northeast-2:000000000000:db:synthetic-source",
    "gitops_revision": "a" * 40,
    "stage": "prepared",
}


def fixture():
    return {"run_id": "synthetic-run-01", "target": dict(TARGET), "checks": [
        {"check_id": name, "run_id": "synthetic-run-01", "target": dict(TARGET),
         "source": source, "status": "PASS", "observed_at_utc": NOW,
         "evidence": {"ref": "synthetic/" + name, "sha256": "a" * 64}}
        for name, source in CHECK_SOURCES.items()
    ]}


def inspect(obj):
    return review(obj, now_utc=NOW, max_age_seconds=300)


class PreflightContractTests(unittest.TestCase):
    def test_all_synthetic_claims_never_authorize_dr(self):
        out = inspect(fixture())
        self.assertEqual(out["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(out["execution_gate"], "HOLD")
        self.assertFalse(out["dr_approved"])
        self.assertFalse(out["live_cloud_state_verified"])

    def test_partial_or_invalid_canonical_target_never_claims_complete(self):
        cases = [
            ("db_instance_id", None),
            ("eks_cluster_name", ""),
            ("source_db_arn", "arn:aws:rds:ap-northeast-2:111111111111:db:other"),
            ("gitops_revision", "not-a-commit"),
            ("stage", "mutating"),
        ]
        for field, value in cases:
            with self.subTest(field=field):
                obj = fixture()
                obj["target"][field] = value
                for check in obj["checks"]:
                    check["target"] = dict(obj["target"])
                out = inspect(obj)
                self.assertEqual(out["contract_review"], "HOLD")
                self.assertEqual(out["execution_gate"], "HOLD")
                self.assertEqual(out["check_results"][0]["status"], "PASS")
                self.assertEqual(out["check_results"][0]["reason_code"],
                                 "CLAIM_PRESENT_NOT_ATTESTED")

    def test_known_failure_preserved_when_canonical_target_incomplete(self):
        obj = fixture()
        del obj["target"]["gitops_revision"]
        for check in obj["checks"]:
            check["target"] = dict(obj["target"])
        obj["checks"][1]["status"] = "FAIL"
        out = inspect(obj)
        self.assertEqual(out["check_results"][1]["status"], "FAIL")
        self.assertEqual(out["contract_review"], "HOLD")

    def test_proven_failure_causes_hold(self):
        obj = fixture()
        obj["checks"][1]["status"] = "FAIL"
        out = inspect(obj)
        self.assertEqual(out["check_results"][1]["status"], "FAIL")
        self.assertEqual(out["contract_review"], "HOLD")

    def test_not_verified_causes_hold(self):
        obj = fixture()
        obj["checks"][1]["status"] = "NOT_VERIFIED"
        self.assertEqual(inspect(obj)["contract_review"], "HOLD")

    def test_missing_required_check_causes_hold(self):
        obj = fixture()
        obj["checks"].pop()
        self.assertEqual(inspect(obj)["check_results"][2]["reason_code"], "MISSING_CHECK")

    def test_duplicate_result_is_not_last_write_wins(self):
        obj = fixture()
        obj["checks"].append(copy.deepcopy(obj["checks"][0]))
        self.assertEqual(inspect(obj)["check_results"][0]["reason_code"], "DUPLICATE_CHECK")

    def test_other_run_pass_cannot_be_reused(self):
        obj = fixture()
        obj["checks"][0]["run_id"] = "prior-run"
        self.assertEqual(inspect(obj)["check_results"][0]["reason_code"], "RUN_OR_TARGET_MISMATCH")

    def test_target_mismatch_causes_hold(self):
        obj = fixture()
        obj["checks"][0]["target"]["region"] = "ap-northeast-2"
        self.assertEqual(inspect(obj)["check_results"][0]["status"], "NOT_VERIFIED")

    def test_stale_and_future_pass_are_blocked(self):
        for stamp in ("2026-11-10T02:34:59Z", "2026-11-10T02:40:01Z"):
            with self.subTest(stamp=stamp):
                obj = fixture()
                obj["checks"][0]["observed_at_utc"] = stamp
                self.assertEqual(inspect(obj)["check_results"][0]["reason_code"],
                                 "STALE_OR_FUTURE_OBSERVATION")

    def test_timeout_or_query_failure_is_not_verified(self):
        obj = fixture()
        obj["checks"][0]["status"] = "NOT_VERIFIED"
        self.assertEqual(inspect(obj)["check_results"][0]["status"], "NOT_VERIFIED")

    def test_missing_evidence_cannot_pass(self):
        obj = fixture()
        obj["checks"][0]["evidence"] = {"ref": "", "sha256": "a" * 64}
        self.assertEqual(inspect(obj)["check_results"][0]["reason_code"],
                         "EVIDENCE_MISSING_OR_INVALID")

    def test_sts_only_claim_cannot_pass_target_identity(self):
        obj = fixture()
        obj["checks"][0]["source"] = "AWS_STS"
        obj["checks"][0]["status"] = "PASS"
        out = inspect(obj)
        self.assertEqual(out["check_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(out["check_results"][0]["reason_code"], "SOURCE_MISMATCH")
        self.assertEqual(out["contract_review"], "HOLD")
        self.assertEqual(out["execution_gate"], "HOLD")

    def test_sts_only_not_verified_is_valid_partial_diagnostic(self):
        obj = fixture()
        obj["checks"][0]["source"] = "AWS_STS"
        obj["checks"][0]["status"] = "NOT_VERIFIED"
        out = inspect(obj)
        self.assertEqual(out["check_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(out["check_results"][0]["reason_code"], "PROBE_UNVERIFIED")
        self.assertEqual(out["contract_review"], "HOLD")

    def test_source_mismatch_cannot_pass(self):
        obj = fixture()
        obj["checks"][0]["source"] = "MANUAL"
        self.assertEqual(inspect(obj)["check_results"][0]["reason_code"], "SOURCE_MISMATCH")

    def test_no_timezone_cannot_pass(self):
        obj = fixture()
        obj["checks"][0]["observed_at_utc"] = "2026-11-10T02:40:00"
        self.assertEqual(inspect(obj)["check_results"][0]["reason_code"], "INVALID_TIMESTAMP")

    def test_sensitive_raw_evidence_not_copied_to_output(self):
        obj = fixture()
        obj["checks"][0]["evidence"]["ref"] = "secret-password-in-fake-url"
        output = str(inspect(obj))
        self.assertNotIn("secret-password-in-fake-url", output)

    def test_unrecognized_check_cannot_be_silently_ignored(self):
        obj = fixture()
        obj["checks"].append({
            "check_id": "UNEXPECTED_WRITE_GATE",
            "status": "FAIL",
            "evidence": {"ref": "synthetic/extra", "sha256": "a" * 64},
        })
        out = inspect(obj)
        self.assertEqual(out["unrecognized_check_count"], 1)
        self.assertEqual(out["contract_review"], "HOLD")
        self.assertEqual(out["execution_gate"], "HOLD")

    def test_malformed_extra_check_cannot_qualify_as_complete(self):
        obj = fixture()
        obj["checks"].append("synthetic invalid record")
        out = inspect(obj)
        self.assertEqual(out["unrecognized_check_count"], 1)
        self.assertEqual(out["contract_review"], "HOLD")

    def test_preserve_safe_probe_reason_in_hold_summary(self):
        obj = fixture()
        obj["checks"][1]["status"] = "FAIL"
        obj["checks"][1]["reason_code"] = "LAG_EXCEEDS_EXPLICIT_POLICY"
        out = inspect(obj)["check_results"][1]
        self.assertEqual(out["status"], "FAIL")
        self.assertEqual(out["reason_code"], "CONDITION_FAILED")
        self.assertEqual(out["probe_reason_code"], "LAG_EXCEEDS_EXPLICIT_POLICY")
        self.assertEqual(out["observed_at_utc"], NOW)
        self.assertEqual(out["declared_evidence_sha256"], "a" * 64)

    def test_reject_untrusted_free_text_reason_and_uri_from_shared_summary(self):
        obj = fixture()
        obj["checks"][1]["status"] = "NOT_VERIFIED"
        obj["checks"][1]["reason_code"] = "failed to reach secret=SECRET_DIAGNOSTIC"
        obj["checks"][1]["evidence"]["ref"] = "https://example.invalid/?token=SECRET_TOKEN"
        out = inspect(obj)
        finding = out["check_results"][1]
        self.assertIsNone(finding["probe_reason_code"])
        self.assertNotIn("SECRET_DIAGNOSTIC", repr(out))
        self.assertNotIn("SECRET_TOKEN", repr(out))

    def test_reused_or_malformed_run_omits_claim_diagnostics(self):
        obj = fixture()
        obj["checks"][1]["status"] = "FAIL"
        obj["checks"][1]["reason_code"] = "CONDITION_FAILED"
        obj["checks"][1]["run_id"] = "another-run"
        finding = inspect(obj)["check_results"][1]
        self.assertEqual(finding["reason_code"], "RUN_OR_TARGET_MISMATCH")
        self.assertIsNone(finding["probe_reason_code"])
        self.assertIsNone(finding["declared_evidence_sha256"])

    def test_utc_offset_zero_is_canonical_utc_in_summary(self):
        obj = fixture()
        obj["checks"][1]["observed_at_utc"] = "2026-11-10T02:40:00+00:00"
        finding = inspect(obj)["check_results"][1]
        self.assertEqual(finding["observed_at_utc"], NOW)
        self.assertEqual(finding["status"], "PASS")

    def test_non_utc_timestamp_is_not_verified(self):
        obj = fixture()
        obj["checks"][1]["observed_at_utc"] = "2026-11-10T11:40:00+09:00"
        finding = inspect(obj)["check_results"][1]
        self.assertEqual(finding["status"], "NOT_VERIFIED")
        self.assertEqual(finding["reason_code"], "INVALID_TIMESTAMP")
        self.assertIsNone(finding["observed_at_utc"])

    def test_malformed_check_id_object_or_list_is_held_not_crashed(self):
        for wrong in ([], {}, ["TARGET_IDENTITY"], {"kind": "check"}):
            with self.subTest(wrong=wrong):
                obj = fixture()
                obj["checks"].append({"check_id": wrong, "status": "PASS"})
                out = inspect(obj)
                self.assertEqual(out["unrecognized_check_count"], 1)
                self.assertEqual(out["contract_review"], "HOLD")
                self.assertEqual(out["execution_gate"], "HOLD")

    def test_malformed_required_status_object_or_list_is_held_not_crashed(self):
        for wrong in ([], {}, ["PASS"], {"value": "PASS"}):
            with self.subTest(wrong=wrong):
                obj = fixture()
                obj["checks"][0]["status"] = wrong
                out = inspect(obj)
                self.assertEqual(out["check_results"][0]["status"], "NOT_VERIFIED")
                self.assertEqual(out["check_results"][0]["reason_code"], "UNKNOWN_STATUS")
                self.assertEqual(out["execution_gate"], "HOLD")

    def test_malformed_status_does_not_hide_known_check_failure(self):
        obj = fixture()
        obj["checks"][0]["status"] = {"unexpected": ["PASS"]}
        obj["checks"][1]["status"] = "FAIL"
        out = inspect(obj)
        self.assertEqual(out["check_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(out["check_results"][1]["status"], "FAIL")
        self.assertEqual(out["contract_review"], "HOLD")

    def test_freshness_policy_must_be_explicit(self):
        with self.assertRaises(ValueError):
            review(fixture(), now_utc=NOW, max_age_seconds=0)


if __name__ == "__main__":
    unittest.main()
