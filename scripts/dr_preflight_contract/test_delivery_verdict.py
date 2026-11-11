"""Synthetic Osaka GitOps/Argo/Pod response tests; no cluster calls."""
import copy
import unittest

from delivery_verdict import build_delivery_check, judge_osaka_delivery
from preflight_contract import review

REV = "a" * 40
DIGEST_BACKEND = "sha256:" + "b" * 64
DIGEST_WEB = "sha256:" + "c" * 64
NOW = "2026-11-10T03:45:00Z"
BASE_PLAN = {
    "account_id": "000000000000",
    "region": "ap-northeast-3",
    "gitops_revision": REV,
    "stage": "prepared",
    "workloads": {
        "backend": {"image_tag": "sha-5e4147a", "replicas": 0,
                    "secret_refs": ["labbit-db-secret-provider"]},
        "web": {"image_tag": "sha-2d8f000", "replicas": 0,
                "secret_refs": ["ghcr-secret"]},
    },
}


def prepared():
    return {
        "gitops": {"revision": REV},
        "apps": {
            name: {
                "revision": REV,
                "sync_status": "Synced",
                "health_status": "Healthy",
                "image_tag": expected["image_tag"],
                "spec_replicas": 0,
                "ready_replicas": 0,
                "secret_refs": list(expected["secret_refs"]),
            } for name, expected in BASE_PLAN["workloads"].items()
        },
    }


def active_plan():
    plan = copy.deepcopy(BASE_PLAN)
    plan["stage"] = "active"
    for name, digest in [("backend", DIGEST_BACKEND), ("web", DIGEST_WEB)]:
        plan["workloads"][name]["replicas"] = 1
        plan["workloads"][name]["image_digest"] = digest
    return plan


def active_observations():
    obs = prepared()
    for name, digest in [("backend", DIGEST_BACKEND), ("web", DIGEST_WEB)]:
        obs["apps"][name]["spec_replicas"] = 1
        obs["apps"][name]["ready_replicas"] = 1
        obs["apps"][name]["running_image_digest"] = digest
        obs["apps"][name]["secret_mount_verified"] = True
    return obs


class DeliveryConfigVerdictTests(unittest.TestCase):
    def test_prepared_zero_replicas_not_fail(self):
        verdict = judge_osaka_delivery(BASE_PLAN, prepared())
        self.assertEqual(verdict["status"], "PASS")
        self.assertEqual(verdict["reason_code"],
                         "DELIVERY_PROFILE_FIELDS_CONSISTENT_ONLY")
        self.assertFalse(verdict["dr_approved"])
        self.assertFalse(verdict["live_cloud_state_verified"])

    def test_prepared_does_not_require_pod_digest_or_secret_mount(self):
        verdict = judge_osaka_delivery(BASE_PLAN, prepared())
        self.assertEqual(verdict["status"], "PASS")

    def test_prepared_has_unexpected_running_pod_fail(self):
        obs = prepared()
        obs["apps"]["backend"]["ready_replicas"] = 1
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_active_requires_real_replicas_and_exact_digest(self):
        verdict = judge_osaka_delivery(active_plan(), active_observations())
        self.assertEqual(verdict["status"], "PASS")
        self.assertFalse(verdict["dr_approved"])

    def test_active_ready_zero_is_fail(self):
        obs = active_observations()
        obs["apps"]["web"]["ready_replicas"] = 0
        self.assertEqual(judge_osaka_delivery(active_plan(), obs)["status"], "FAIL")

    def test_active_running_digest_mismatch_is_fail(self):
        obs = active_observations()
        obs["apps"]["web"]["running_image_digest"] = "sha256:" + "d" * 64
        self.assertEqual(judge_osaka_delivery(active_plan(), obs)["status"], "FAIL")

    def test_active_running_digest_missing_not_verified(self):
        obs = active_observations()
        obs["apps"]["web"]["running_image_digest"] = None
        self.assertEqual(judge_osaka_delivery(active_plan(), obs)["status"],
                         "NOT_VERIFIED")

    def test_active_secret_mount_not_proven_not_verified(self):
        obs = active_observations()
        obs["apps"]["backend"]["secret_mount_verified"] = False
        self.assertEqual(judge_osaka_delivery(active_plan(), obs)["status"],
                         "NOT_VERIFIED")

    def test_missing_secret_reference_is_fail(self):
        obs = prepared()
        obs["apps"]["backend"]["secret_refs"] = []
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_argo_out_of_sync_is_fail(self):
        obs = prepared()
        obs["apps"]["backend"]["sync_status"] = "OutOfSync"
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_argo_degraded_is_fail(self):
        obs = prepared()
        obs["apps"]["backend"]["health_status"] = "Degraded"
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_wrong_web_image_tag_is_fail(self):
        obs = prepared()
        obs["apps"]["web"]["image_tag"] = "sha-0000000"
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_wrong_argo_revision_is_fail(self):
        obs = prepared()
        obs["apps"]["web"]["revision"] = "f" * 40
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_wrong_gitops_revision_is_fail(self):
        obs = prepared()
        obs["gitops"]["revision"] = "f" * 40
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"], "FAIL")

    def test_missing_app_is_not_verified(self):
        obs = prepared()
        del obs["apps"]["backend"]
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"],
                         "NOT_VERIFIED")

    def test_timeout_reading_argo_is_not_verified(self):
        obs = prepared()
        obs["apps"] = {"error": "timeout"}
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"],
                         "NOT_VERIFIED")

    def test_missing_replica_observation_is_not_verified(self):
        obs = prepared()
        obs["apps"]["web"]["spec_replicas"] = None
        self.assertEqual(judge_osaka_delivery(BASE_PLAN, obs)["status"],
                         "NOT_VERIFIED")

    def test_bad_or_missing_explicit_plan_is_not_verified(self):
        for mutation in (
            lambda p: p.update(gitops_revision="not-a-sha"),
            lambda p: p.update(stage="unknown"),
            lambda p: p.update(account_id="not-an-id"),
            lambda p: p.update(region="ap-northeast-2"),
            lambda p: p["workloads"]["web"].update(replicas=1),
            lambda p: p["workloads"]["backend"].update(secret_refs=[]),
        ):
            with self.subTest(mutation=mutation):
                plan = copy.deepcopy(BASE_PLAN)
                mutation(plan)
                self.assertEqual(judge_osaka_delivery(plan, prepared())["status"],
                                 "NOT_VERIFIED")

    def test_active_expected_digest_missing_not_verified(self):
        plan = active_plan()
        del plan["workloads"]["web"]["image_digest"]
        self.assertEqual(judge_osaka_delivery(plan, active_observations())["status"],
                         "NOT_VERIFIED")

    def test_config_check_only_never_authorizes_dr(self):
        check = build_delivery_check(
            BASE_PLAN, prepared(), run_id="synthetic-delivery-01",
            observed_at_utc=NOW, evidence_ref="synthetic/argo.json",
            evidence_sha256="a" * 64,
        )
        self.assertEqual(check["status"], "PASS")
        output = review({
            "run_id": "synthetic-delivery-01",
            "target": check["target"], "checks": [check],
        }, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][2]["status"], "PASS")
        self.assertEqual(output["contract_review"], "HOLD")
        self.assertEqual(output["execution_gate"], "HOLD")

    def test_declared_mismatch_propagates_to_hold(self):
        obs = prepared()
        obs["apps"]["backend"]["revision"] = "e" * 40
        check = build_delivery_check(
            BASE_PLAN, obs, run_id="synthetic-delivery-02",
            observed_at_utc=NOW, evidence_ref="synthetic/argo.json",
            evidence_sha256="a" * 64,
        )
        output = review({
            "run_id": "synthetic-delivery-02",
            "target": check["target"], "checks": [check],
        }, now_utc=NOW, max_age_seconds=300)
        self.assertEqual(output["check_results"][2]["status"], "FAIL")
        self.assertEqual(output["execution_gate"], "HOLD")


if __name__ == "__main__":
    unittest.main()
