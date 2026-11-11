"""Pure three-check integration contract: synthetic, no AWS or DR GO."""
import copy
import unittest

from assemble_preflight import CHECKS, assemble_preflight
from preflight_contract import review
from test_delivery_verdict import BASE_PLAN, prepared
from test_read_only_verdict import PLAN as IDENTITY_PLAN, readings
from test_replica_verdict import PLAN as REPLICA_PLAN, snapshot

NOW = "2026-11-10T03:45:00Z"
RUN = "synthetic-unified-01"


def fixture():
    identity = copy.deepcopy(IDENTITY_PLAN)
    # Align the synthetic resource target across identity and replica checks.
    identity["db_instance_id"] = REPLICA_PLAN["replica_id"]
    obs_identity = readings()
    obs_identity["rds"]["DBInstances"][0]["DBInstanceIdentifier"] = REPLICA_PLAN["replica_id"]
    obs_identity["rds"]["DBInstances"][0]["DBInstanceArn"] = (
        f"arn:aws:rds:ap-northeast-3:{identity['account_id']}:db:{REPLICA_PLAN['replica_id']}"
    )

    replica = copy.deepcopy(REPLICA_PLAN)
    replica_observation = snapshot()
    replica_observation["replica_lag"]["timestamp_utc"] = NOW
    delivery = copy.deepcopy(BASE_PLAN)
    return {
        "run_id": RUN,
        "identity_plan": identity,
        "replica_plan": replica,
        "delivery_plan": delivery,
        "observations": {
            "identity": obs_identity,
            "replica": replica_observation,
            "delivery": prepared(),
        },
        "observed_at_utc": {check: NOW for check in CHECKS},
        "evidence": {check: {"ref": f"synthetic/{check}.json",
                            "sha256": "a" * 64} for check in CHECKS},
        "now_utc": NOW,
    }


def bundle(payload):
    return assemble_preflight(**payload)


def checked(payload):
    obj = bundle(payload)
    return obj, review(obj, now_utc=NOW, max_age_seconds=300)


class UnifiedPreflightTests(unittest.TestCase):
    def test_three_independently_valid_claims_have_same_canonical_target(self):
        obj, outcome = checked(fixture())
        self.assertEqual([c["check_id"] for c in obj["checks"]], list(CHECKS))
        self.assertTrue(all(c["target"] == obj["target"] for c in obj["checks"]))
        self.assertEqual([c["status"] for c in obj["checks"]], ["PASS"] * 3)
        self.assertEqual(outcome["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(outcome["execution_gate"], "HOLD")
        self.assertFalse(outcome["dr_approved"])

    def test_replicas_and_identity_must_reference_same_database(self):
        data = fixture()
        data["replica_plan"]["replica_id"] = "another-osaka-replica"
        obj, outcome = checked(data)
        # Cross-plan mismatch blocks every PASS, but a known RDS identity
        # contradiction remains FAIL rather than being silently downgraded.
        self.assertTrue(all(c["status"] != "PASS" for c in obj["checks"]))
        self.assertEqual(obj["checks"][1]["status"], "FAIL")
        self.assertEqual(outcome["check_results"][1]["status"], "FAIL")
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_account_mismatch_between_plans_hold(self):
        data = fixture()
        data["delivery_plan"]["account_id"] = "111111111111"
        _, outcome = checked(data)
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_region_mismatch_between_plans_hold(self):
        data = fixture()
        data["replica_plan"]["region"] = "ap-northeast-2"
        _, outcome = checked(data)
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_known_probe_failure_survives_unrelated_plan_mismatch(self):
        data = fixture()
        data["delivery_plan"]["account_id"] = "111111111111"
        data["observations"]["replica"]["replica_lag"]["value"] = 100
        obj, outcome = checked(data)
        self.assertEqual(obj["checks"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(obj["checks"][1]["status"], "FAIL")
        self.assertEqual(obj["checks"][1]["reason_code"], "LAG_EXCEEDS_EXPLICIT_POLICY")
        self.assertEqual(outcome["check_results"][1]["status"], "FAIL")
        self.assertEqual(outcome["contract_review"], "HOLD")
        self.assertEqual(outcome["execution_gate"], "HOLD")

    def test_inconsistent_plan_never_turns_clean_probe_into_pass(self):
        data = fixture()
        data["replica_plan"]["region"] = "ap-northeast-2"
        obj, outcome = checked(data)
        self.assertTrue(all(c["status"] != "PASS" for c in obj["checks"]))
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_replica_lag_over_explicit_policy_hold(self):
        data = fixture()
        data["observations"]["replica"]["replica_lag"]["value"] = 100
        obj, outcome = checked(data)
        self.assertEqual(obj["checks"][1]["status"], "FAIL")
        self.assertEqual(outcome["check_results"][1]["status"], "FAIL")
        self.assertEqual(outcome["execution_gate"], "HOLD")

    def test_missing_argo_live_claim_hold(self):
        data = fixture()
        data["observations"]["delivery"] = None
        obj, outcome = checked(data)
        self.assertEqual(obj["checks"][2]["status"], "NOT_VERIFIED")
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_missing_evidence_reference_hold(self):
        data = fixture()
        data["evidence"]["TARGET_IDENTITY"] = {"ref": "", "sha256": "a" * 64}
        _, outcome = checked(data)
        self.assertEqual(outcome["check_results"][0]["status"], "NOT_VERIFIED")

    def test_old_observation_in_one_check_hold(self):
        data = fixture()
        data["observed_at_utc"]["DELIVERY_CONFIG"] = "2026-11-10T03:39:59Z"
        _, outcome = checked(data)
        self.assertEqual(outcome["check_results"][2]["reason_code"],
                         "STALE_OR_FUTURE_OBSERVATION")
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_missing_observation_time_hold(self):
        data = fixture()
        del data["observed_at_utc"]["OSAKA_REPLICA_METADATA"]
        _, outcome = checked(data)
        self.assertEqual(outcome["check_results"][1]["status"], "NOT_VERIFIED")

    def test_bad_run_id_hold(self):
        data = fixture()
        data["run_id"] = "not valid containing spaces"
        _, outcome = checked(data)
        self.assertEqual(outcome["contract_review"], "HOLD")

    def test_raw_provider_payload_does_not_leak_into_output(self):
        data = fixture()
        data["observations"]["identity"]["rds"]["DBInstances"][0]["Endpoint"] = {
            "Address": "SECRET_SYNTHETIC_MARKER"
        }
        obj, outcome = checked(data)
        self.assertNotIn("SECRET_SYNTHETIC_MARKER", repr(obj))
        self.assertNotIn("SECRET_SYNTHETIC_MARKER", repr(outcome))


if __name__ == "__main__":
    unittest.main()
