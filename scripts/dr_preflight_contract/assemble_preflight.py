"""Bundle three OFFLINE DR check verdicts under a single RUN and target.

No cloud calls, no attestation, no mutation, and no GO. Input observations,
timestamps, evidence pointers and plans are merely external claims. A future
trusted executor must prove their provenance, freshness and approval.
"""
from __future__ import annotations

from delivery_verdict import judge_osaka_delivery
from read_only_verdict import judge_target_identity
from replica_verdict import judge_osaka_replica

CHECKS = ("TARGET_IDENTITY", "OSAKA_REPLICA_METADATA", "DELIVERY_CONFIG")


def assemble_preflight(*, run_id: str, identity_plan: dict,
                       replica_plan: dict, delivery_plan: dict,
                       observations: dict, observed_at_utc: dict,
                       evidence: dict, now_utc: str) -> dict:
    """Construct one draft wire payload with a canonical target on all checks.

    Does not call review() automatically: the caller needs to run the
    fail-closed contract reviewer and verify evidence bytes/provenance.
    """
    identity_plan = identity_plan if isinstance(identity_plan, dict) else {}
    replica_plan = replica_plan if isinstance(replica_plan, dict) else {}
    delivery_plan = delivery_plan if isinstance(delivery_plan, dict) else {}

    target = {
        "account_id": identity_plan.get("account_id"),
        "region": identity_plan.get("region"),
        "db_instance_id": identity_plan.get("db_instance_id"),
        "eks_cluster_name": identity_plan.get("eks_cluster_name"),
        "source_db_arn": replica_plan.get("source_db_arn"),
        "gitops_revision": delivery_plan.get("gitops_revision"),
        "stage": delivery_plan.get("stage"),
    }
    consistent_plan = (
        identity_plan.get("account_id") == replica_plan.get("account_id")
        == delivery_plan.get("account_id")
        and identity_plan.get("region") == replica_plan.get("region")
        == delivery_plan.get("region") == "ap-northeast-3"
        and identity_plan.get("db_instance_id") == replica_plan.get("replica_id")
        and isinstance(target["db_instance_id"], str)
        and bool(target["db_instance_id"])
    )

    observations = observations if isinstance(observations, dict) else {}
    observed_at_utc = observed_at_utc if isinstance(observed_at_utc, dict) else {}
    evidence = evidence if isinstance(evidence, dict) else {}

    results = (
        judge_target_identity(identity_plan, observations.get("identity")),
        judge_osaka_replica(replica_plan, observations.get("replica"),
                            now_utc=now_utc),
        judge_osaka_delivery(delivery_plan, observations.get("delivery")),
    )
    output = []
    for verdict in results:
        check_id = verdict["check_id"]
        proof = evidence.get(check_id)
        proof = proof if isinstance(proof, dict) else {}
        status = verdict["status"]
        reason = verdict["reason_code"]
        if not consistent_plan:
            # Plan inconsistency forbids PASS; preserve a separately proven
            # FAIL so an unrelated plan mismatch never masks the diagnosis.
            if status != "FAIL":
                status = "NOT_VERIFIED"
                reason = "RUN_PLAN_CROSSCHECK_MISMATCH"
        output.append({
            "check_id": check_id,
            "run_id": run_id,
            "target": dict(target),
            "source": verdict["source"],
            "status": status,
            "reason_code": reason,
            "observed_at_utc": observed_at_utc.get(check_id),
            "evidence": {
                "ref": proof.get("ref"),
                "sha256": proof.get("sha256"),
            },
        })

    return {"run_id": run_id, "target": target, "checks": output}
