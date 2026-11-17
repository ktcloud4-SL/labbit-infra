"""Synthetic-only boundary tests. Never touches AWS, DB or Argo."""
import copy
import hashlib
import unittest

from read_only_verdict import (build_target_identity_check, judge_target_identity,
                               verify_evidence_bytes)
from preflight_contract import review

ACCOUNT = "000000000000"
REGION = "ap-northeast-3"
DB = "synthetic-osaka-replica"
CLUSTER = "synthetic-osaka-eks"
PLAN = {
    "account_id": ACCOUNT,
    "region": REGION,
    "db_instance_id": DB,
    "eks_cluster_name": CLUSTER,
}


def readings():
    return {
        "sts": {
            "Account": ACCOUNT,
            "Arn": f"arn:aws:sts::{ACCOUNT}:assumed-role/synthetic-role/offline",
        },
        "rds": {
            "DBInstances": [{
                "DBInstanceIdentifier": DB,
                "DBInstanceArn": f"arn:aws:rds:{REGION}:{ACCOUNT}:db:{DB}",
                "DBInstanceStatus": "available",
            }],
        },
        "eks": {
            "cluster": {
                "name": CLUSTER,
                "arn": f"arn:aws:eks:{REGION}:{ACCOUNT}:cluster/{CLUSTER}",
                "status": "ACTIVE",
            },
        },
    }


class TargetIdentityVerdictTests(unittest.TestCase):
    def test_complete_matching_fields_only_prove_consistency(self):
        out = judge_target_identity(PLAN, readings())
        self.assertEqual(out["status"], "PASS")
        self.assertEqual(out["reason_code"], "SNAPSHOT_FIELDS_CONSISTENT_ONLY")
        self.assertEqual(len(out["verified_fields"]), 6)
        self.assertFalse(out["dr_approved"])
        self.assertFalse(out["live_cloud_state_verified"])

    def test_wrong_sts_account_proven_mismatch(self):
        sample = readings()
        sample["sts"]["Account"] = "111111111111"
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_sts_arn_account_differs_even_when_account_matches(self):
        sample = readings()
        sample["sts"]["Arn"] = "arn:aws:sts::111111111111:assumed-role/synthetic-role/offline"
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_wrong_rds_arn_proven_mismatch(self):
        sample = readings()
        sample["rds"]["DBInstances"][0]["DBInstanceArn"] = (
            f"arn:aws:rds:ap-northeast-2:{ACCOUNT}:db:{DB}"
        )
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_wrong_rds_identifier_proven_mismatch(self):
        sample = readings()
        sample["rds"]["DBInstances"][0]["DBInstanceIdentifier"] = "unplanned-db"
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_wrong_eks_arn_proven_mismatch(self):
        sample = readings()
        sample["eks"]["cluster"]["arn"] = (
            f"arn:aws:eks:ap-northeast-2:{ACCOUNT}:cluster/{CLUSTER}"
        )
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_wrong_cluster_name_proven_mismatch(self):
        sample = readings()
        sample["eks"]["cluster"]["name"] = "unplanned-cluster"
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_missing_sts_evidence_not_verified(self):
        sample = readings()
        sample["sts"] = {"Account": ACCOUNT}
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "NOT_VERIFIED")

    def test_eks_timeout_not_verified(self):
        sample = readings()
        sample["eks"] = {"error": "Timeout"}
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "NOT_VERIFIED")

    def test_missing_rds_or_multiple_instances_not_verified(self):
        for value in (None, [], readings()["rds"]["DBInstances"] * 2):
            with self.subTest(value=value):
                sample = readings()
                sample["rds"] = {"DBInstances": value}
                self.assertEqual(judge_target_identity(PLAN, sample)["status"], "NOT_VERIFIED")

    def test_conflict_not_hidden_by_unrelated_timeout(self):
        sample = readings()
        sample["sts"]["Account"] = "111111111111"
        sample["eks"] = {"error": "Timeout"}
        self.assertEqual(judge_target_identity(PLAN, sample)["status"], "FAIL")

    def test_unapproved_or_incomplete_plan_cannot_pass(self):
        for field, value in (("account_id", "bad"), ("region", "ap-northeast-2"),
                             ("db_instance_id", ""), ("eks_cluster_name", None)):
            with self.subTest(field=field):
                plan = copy.deepcopy(PLAN)
                plan[field] = value
                self.assertEqual(judge_target_identity(plan, readings())["status"],
                                 "NOT_VERIFIED")

    def test_no_live_source_gives_not_verified(self):
        self.assertEqual(judge_target_identity(PLAN, None)["status"], "NOT_VERIFIED")

    def test_verdict_wires_to_contract_but_never_goes_live(self):
        raw = b"synthetic-identity-snapshot"
        result = build_target_identity_check(
            PLAN, readings(), run_id="synthetic-run-verified",
            observed_at_utc="2026-11-10T02:40:00Z",
            evidence_ref="synthetic/sts-rds-eks.json",
            evidence_sha256=hashlib.sha256(raw).hexdigest(),
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["source"], "AWS_STS_RDS_EKS")
        output = review({
            "run_id": "synthetic-run-verified",
            "target": result["target"],
            "checks": [result],
        }, now_utc="2026-11-10T02:40:00Z", max_age_seconds=300)
        self.assertEqual(output["check_results"][0]["status"], "PASS")
        self.assertEqual(output["check_results"][1]["status"], "NOT_VERIFIED")
        self.assertEqual(output["contract_review"], "HOLD")
        self.assertEqual(output["execution_gate"], "HOLD")

    def test_verdict_wire_preserves_known_mismatch_and_hold(self):
        sample = readings()
        sample["rds"]["DBInstances"][0]["DBInstanceIdentifier"] = "not-planned"
        result = build_target_identity_check(
            PLAN, sample, run_id="synthetic-run-verified",
            observed_at_utc="2026-11-10T02:40:00Z",
            evidence_ref="synthetic/identity.json",
            evidence_sha256="a" * 64,
        )
        self.assertEqual(result["status"], "FAIL")
        out = review({"run_id": "synthetic-run-verified",
                      "target": result["target"], "checks": [result]},
                     now_utc="2026-11-10T02:40:00Z", max_age_seconds=300)
        self.assertEqual(out["check_results"][0]["status"], "FAIL")
        self.assertEqual(out["execution_gate"], "HOLD")

    def test_output_does_not_echo_sensitive_source_data(self):
        sample = readings()
        sample["rds"]["DBInstances"][0]["Endpoint"] = {"Address": "SECRET_URL_MARKER"}
        sample["sts"]["Arn"] += "-SUPER_SECRET_MARKER"
        out = judge_target_identity(PLAN, sample)
        self.assertNotIn("SECRET_URL_MARKER", str(out))
        self.assertNotIn("SUPER_SECRET_MARKER", str(out))


class EvidenceBytesVerdictTests(unittest.TestCase):
    def test_matching_bytes_never_claim_provenance(self):
        raw = b"synthetic-only-evidence"
        out = verify_evidence_bytes(raw, hashlib.sha256(raw).hexdigest())
        self.assertEqual(out["status"], "PASS")
        self.assertFalse(out["source_authenticity_verified"])
        self.assertFalse(out["seal_verified"])
        self.assertFalse(out["dr_approved"])

    def test_tampered_bytes_fail(self):
        raw = b"synthetic-only-evidence"
        out = verify_evidence_bytes(raw + b"tampered", hashlib.sha256(raw).hexdigest())
        self.assertEqual(out["status"], "FAIL")

    def test_missing_bytes_not_verified(self):
        self.assertEqual(verify_evidence_bytes(None, "a" * 64)["status"], "NOT_VERIFIED")
        self.assertEqual(verify_evidence_bytes(b"", "a" * 64)["status"], "NOT_VERIFIED")

    def test_bad_claimed_digest_not_verified(self):
        self.assertEqual(verify_evidence_bytes(b"payload", "bad")["status"],
                         "NOT_VERIFIED")
        self.assertEqual(verify_evidence_bytes(b"payload", None)["status"],
                         "NOT_VERIFIED")


if __name__ == "__main__":
    unittest.main()
