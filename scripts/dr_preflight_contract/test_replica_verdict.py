"""Synthetic RDS/CloudWatch claims only, no AWS credentials or network."""
import copy
import unittest

from preflight_contract import review
from replica_verdict import build_replica_check, judge_osaka_replica

ACCOUNT = "000000000000"
REPLICA = "synthetic-osaka-replica"
SOURCE = f"arn:aws:rds:ap-northeast-2:{ACCOUNT}:db:synthetic-seoul-source"
NOW = "2026-11-10T03:00:00Z"
PLAN = {
    "account_id": ACCOUNT,
    "region": "ap-northeast-3",
    "replica_id": REPLICA,
    "source_db_arn": SOURCE,
    # Both are EXPLICIT, synthetic policy candidates; not team-approved limits.
    "max_lag_seconds": 15.0,
    "max_observation_age_seconds": 180,
}


def snapshot():
    return {
        "rds": {"DBInstances": [{
            "DBInstanceIdentifier": REPLICA,
            "DBInstanceArn": f"arn:aws:rds:ap-northeast-3:{ACCOUNT}:db:{REPLICA}",
            "ReadReplicaSourceDBInstanceIdentifier": SOURCE,
            "Engine": "postgres",
            "DBInstanceStatus": "available",
        }]},
        "replica_lag": {
            "metric_name": "ReplicaLag",
            "namespace": "AWS/RDS",
            "db_instance_identifier": REPLICA,
            "unit": "Seconds",
            "timestamp_utc": "2026-11-10T02:59:00Z",
            "value": 3.0,
        },
    }


def judge(obs=None, plan=None, now=NOW):
    return judge_osaka_replica(
        copy.deepcopy(PLAN if plan is None else plan),
        copy.deepcopy(snapshot() if obs is None else obs),
        now_utc=now,
    )


class OsakaReplicaVerdictTests(unittest.TestCase):
    def test_matching_fields_are_only_metadata_pass(self):
        outcome = judge()
        self.assertEqual(outcome["status"], "PASS")
        self.assertEqual(outcome["reason_code"],
                         "REPLICA_METADATA_AND_LAG_FIELDS_CONSISTENT_ONLY")
        self.assertFalse(outcome["dr_approved"])
        self.assertFalse(outcome["live_cloud_state_verified"])

    def test_wrong_source_arn_is_fail(self):
        obs = snapshot()
        obs["rds"]["DBInstances"][0]["ReadReplicaSourceDBInstanceIdentifier"] = (
            "arn:aws:rds:ap-northeast-2:111111111111:db:another-source")
        self.assertEqual(judge(obs)["status"], "FAIL")

    def test_wrong_replica_arn_is_fail(self):
        obs = snapshot()
        obs["rds"]["DBInstances"][0]["DBInstanceArn"] = (
            f"arn:aws:rds:ap-northeast-2:{ACCOUNT}:db:{REPLICA}")
        self.assertEqual(judge(obs)["status"], "FAIL")

    def test_wrong_replica_id_is_fail(self):
        obs = snapshot()
        obs["rds"]["DBInstances"][0]["DBInstanceIdentifier"] = "wrong-id"
        self.assertEqual(judge(obs)["status"], "FAIL")

    def test_wrong_engine_or_known_bad_status_is_fail(self):
        for key, value in (("Engine", "mysql"), ("DBInstanceStatus", "failed")):
            with self.subTest(key=key):
                obs = snapshot()
                obs["rds"]["DBInstances"][0][key] = value
                self.assertEqual(judge(obs)["status"], "FAIL")

    def test_missing_db_status_is_not_verified(self):
        obs = snapshot()
        del obs["rds"]["DBInstances"][0]["DBInstanceStatus"]
        self.assertEqual(judge(obs)["status"], "NOT_VERIFIED")

    def test_missing_rds_or_multiple_instances_are_not_verified(self):
        for instances in (None, [], snapshot()["rds"]["DBInstances"] * 2):
            with self.subTest(instances=instances):
                obs = snapshot()
                obs["rds"]["DBInstances"] = instances
                self.assertEqual(judge(obs)["status"], "NOT_VERIFIED")

    def test_missing_metric_or_timeout_is_not_verified(self):
        for metric in (None, {"error": "timeout"}, {}):
            with self.subTest(metric=metric):
                obs = snapshot()
                obs["replica_lag"] = metric
                self.assertEqual(judge(obs)["status"], "NOT_VERIFIED")

    def test_wrong_metric_dimension_is_fail(self):
        obs = snapshot()
        obs["replica_lag"]["db_instance_identifier"] = "seoul-source"
        self.assertEqual(judge(obs)["status"], "FAIL")

    def test_wrong_metric_name_or_unit_is_fail(self):
        for field, value in (("metric_name", "CPUUtilization"),
                             ("namespace", "Custom"),
                             ("unit", "Milliseconds")):
            with self.subTest(field=field):
                obs = snapshot()
                obs["replica_lag"][field] = value
                self.assertEqual(judge(obs)["status"], "FAIL")

    def test_lag_over_explicit_limit_fails(self):
        obs = snapshot()
        obs["replica_lag"]["value"] = 15.1
        self.assertEqual(judge(obs)["status"], "FAIL")
        self.assertEqual(judge(obs)["reason_code"], "LAG_EXCEEDS_EXPLICIT_POLICY")

    def test_boundary_lag_equal_limit_is_only_metadata_pass(self):
        obs = snapshot()
        obs["replica_lag"]["value"] = 15.0
        self.assertEqual(judge(obs)["status"], "PASS")

    def test_negative_unknown_lag_and_nan_not_verified(self):
        for value in (-1, -3, float("nan"), float("inf"), None, True, "0"):
            with self.subTest(value=value):
                obs = snapshot()
                obs["replica_lag"]["value"] = value
                self.assertEqual(judge(obs)["status"], "NOT_VERIFIED")

    def test_stale_or_future_metric_is_not_verified(self):
        for stamp in ("2026-11-10T02:56:59Z", "2026-11-10T03:00:01Z"):
            with self.subTest(stamp=stamp):
                obs = snapshot()
                obs["replica_lag"]["timestamp_utc"] = stamp
                self.assertEqual(judge(obs)["status"], "NOT_VERIFIED")

    def test_timezone_less_metric_is_not_verified(self):
        obs = snapshot()
        obs["replica_lag"]["timestamp_utc"] = "2026-11-10T02:59:00"
        self.assertEqual(judge(obs)["status"], "NOT_VERIFIED")

    def test_missing_or_invalid_policy_disallows_pass(self):
        for field, value in (("max_lag_seconds", None), ("max_lag_seconds", -1),
                             ("max_lag_seconds", True),
                             ("max_observation_age_seconds", 0),
                             ("max_observation_age_seconds", None),
                             ("source_db_arn", "synthetic-source"),
                             ("account_id", "not-an-account")):
            with self.subTest(field=field):
                plan = copy.deepcopy(PLAN)
                plan[field] = value
                self.assertEqual(judge(plan=plan)["status"], "NOT_VERIFIED")

    def test_known_source_conflict_not_hidden_by_missing_metric(self):
        obs = snapshot()
        obs["rds"]["DBInstances"][0]["ReadReplicaSourceDBInstanceIdentifier"] = (
            f"arn:aws:rds:ap-northeast-2:{ACCOUNT}:db:other")
        obs["replica_lag"] = {"error": "timeout"}
        self.assertEqual(judge(obs)["status"], "FAIL")

    def test_lag_zero_still_never_proves_single_writer_or_rpo(self):
        obs = snapshot()
        obs["replica_lag"]["value"] = 0
        res = judge(obs)
        self.assertEqual(res["status"], "PASS")
        self.assertFalse(res["dr_approved"])
        self.assertNotIn("rpo_verified", res)
        self.assertNotIn("fencing_verified", res)

    def test_run_wire_is_still_hold_without_other_checks(self):
        check = build_replica_check(
            PLAN, snapshot(), run_id="synthetic-run-03", now_utc=NOW,
            observed_at_utc=NOW, evidence_ref="synthetic/replica.json",
            evidence_sha256="a" * 64,
        )
        self.assertEqual(check["status"], "PASS")
        self.assertEqual(check["source"], "AWS_RDS")
        output = review({
            "run_id": "synthetic-run-03",
            "target": check["target"],
            "checks": [check],
        }, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][1]["status"], "PASS")
        self.assertEqual(output["check_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(output["execution_gate"], "HOLD")
        self.assertEqual(output["contract_review"], "HOLD")

    def test_run_wire_known_failure_propagates_as_fail(self):
        obs = snapshot()
        obs["replica_lag"]["value"] = 99
        check = build_replica_check(
            PLAN, obs, run_id="synthetic-run-04", now_utc=NOW,
            observed_at_utc=NOW, evidence_ref="synthetic/replica.json",
            evidence_sha256="a" * 64,
        )
        output = review({
            "run_id": "synthetic-run-04", "target": check["target"],
            "checks": [check],
        }, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][1]["status"], "FAIL")
        self.assertEqual(output["execution_gate"], "HOLD")


if __name__ == "__main__":
    unittest.main()
