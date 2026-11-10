"""OFFLINE candidate verdict for Osaka GitOps/Argo workload configuration.

Receives normalized, untrusted read-only claims. Makes no Kubernetes, GitHub,
Argo or AWS request. Prepared (0 replicas) != active (serving user traffic).
"""
from __future__ import annotations

import re

SHA = re.compile(r"^[a-f0-9]{40}$")
IMAGE_TAG = re.compile(r"^sha-[a-f0-9]{7,40}$")
REQUIRED = ("backend", "web")
STAGES = ("prepared", "active")


def judge_osaka_delivery(plan: dict, observations: dict) -> dict:
    """Compare explicit GitOps/Argo/POD claims to plan; never authorize sync.

    The caller must attest provenance, freshness, SecretProviderClass contents,
    Pod image digests and functional readiness separately.
    """
    def result(status, reason, checked=()):
        return {
            "check_id": "DELIVERY_CONFIG",
            "source": "GITOPS_OR_K8S",
            "status": status,
            "reason_code": reason,
            "verified_fields": list(checked),
            "live_cloud_state_verified": False,
            "dr_approved": False,
        }

    if not isinstance(plan, dict):
        return result("NOT_VERIFIED", "INVALID_PLAN")
    commit = plan.get("gitops_revision")
    stage = plan.get("stage")
    expected = plan.get("workloads")
    account = plan.get("account_id")
    region = plan.get("region")
    if (
        not isinstance(account, str) or not re.fullmatch(r"[0-9]{12}", account)
        or region != "ap-northeast-3"
        or not isinstance(commit, str) or not SHA.fullmatch(commit)
        or stage not in STAGES
        or not isinstance(expected, dict) or set(expected) != set(REQUIRED)
    ):
        return result("NOT_VERIFIED", "INVALID_PLAN")
    for role in REQUIRED:
        entry = expected[role]
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("image_tag"), str)
            or not IMAGE_TAG.fullmatch(entry["image_tag"])
            or type(entry.get("replicas")) is not int
            or (stage == "prepared" and entry["replicas"] != 0)
            or (stage == "active" and entry["replicas"] < 1)
            or not isinstance(entry.get("secret_refs"), list)
            or not entry["secret_refs"]
            or any(not isinstance(v, str) or not v.strip()
                   for v in entry["secret_refs"])
            or (stage == "active" and (
                not isinstance(entry.get("image_digest"), str)
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", entry["image_digest"])
            ))
        ):
            return result("NOT_VERIFIED", "INVALID_WORKLOAD_PLAN")

    if not isinstance(observations, dict):
        return result("NOT_VERIFIED", "OBSERVATIONS_MISSING")

    missing, conflicts, checked = [], [], []

    def field(name, got, want):
        if got is None or isinstance(got, str) and not got.strip():
            missing.append(name)
        elif got != want:
            conflicts.append(name)
        else:
            checked.append(name)

    gitops = observations.get("gitops")
    if not isinstance(gitops, dict):
        missing.append("gitops")
    else:
        field("gitops_revision", gitops.get("revision"), commit)

    apps = observations.get("apps")
    if not isinstance(apps, dict):
        missing.append("argo_applications")
        apps = {}

    for role in REQUIRED:
        item = apps.get(role)
        if not isinstance(item, dict):
            missing.append(role + "_argo_pod")
            continue
        desired = expected[role]
        field(role + "_argo_revision", item.get("revision"), commit)
        field(role + "_argo_sync", item.get("sync_status"), "Synced")
        field(role + "_argo_health", item.get("health_status"), "Healthy")
        field(role + "_image_tag", item.get("image_tag"), desired["image_tag"])

        replicas = item.get("spec_replicas")
        ready = item.get("ready_replicas")
        if type(replicas) is not int or type(ready) is not int:
            missing.append(role + "_replica_observation")
        else:
            field(role + "_desired_replicas", replicas, desired["replicas"])
            if stage == "prepared":
                field(role + "_ready_replicas", ready, 0)
            elif ready < 0 or ready > replicas:
                conflicts.append(role + "_invalid_ready_count")
            elif ready < desired["replicas"]:
                conflicts.append(role + "_not_ready")
            else:
                checked.append(role + "_ready")

        secret_refs = item.get("secret_refs")
        if not isinstance(secret_refs, list):
            missing.append(role + "_secret_refs")
        elif not all(v in secret_refs for v in desired["secret_refs"]):
            conflicts.append(role + "_missing_secret_reference")
        else:
            checked.append(role + "_secret_refs")

        # Prepared has no running Pods. A live image digest/mount is not
        # observable in a 0-Pod stage; do not invent it.
        if stage == "active":
            digest = item.get("running_image_digest")
            if not isinstance(digest, str) or not digest.strip():
                missing.append(role + "_running_image_digest")
            elif digest != desired["image_digest"]:
                conflicts.append(role + "_running_digest_mismatch")
            else:
                checked.append(role + "_running_digest_exact_match")
            if item.get("secret_mount_verified") is not True:
                missing.append(role + "_secret_mount_not_verified")

    if conflicts:
        return result("FAIL", "DELIVERY_DECLARED_OR_LIVE_MISMATCH", checked)
    if missing:
        return result("NOT_VERIFIED", "DELIVERY_OBSERVATION_INCOMPLETE", checked)
    return result("PASS", "DELIVERY_PROFILE_FIELDS_CONSISTENT_ONLY", checked)


def build_delivery_check(plan: dict, observations: dict, *, run_id: str,
                         observed_at_utc: str, evidence_ref: str,
                         evidence_sha256: str) -> dict:
    verdict = judge_osaka_delivery(plan, observations)
    # Contract's top-level target must be agreed across all three checks.
    target = {
        "account_id": plan.get("account_id") if isinstance(plan, dict) else None,
        "region": plan.get("region") if isinstance(plan, dict) else None,
        "gitops_revision": plan.get("gitops_revision") if isinstance(plan, dict) else None,
        "stage": plan.get("stage") if isinstance(plan, dict) else None,
    }
    return {
        "check_id": verdict["check_id"], "run_id": run_id,
        "target": target, "source": verdict["source"],
        "status": verdict["status"], "reason_code": verdict["reason_code"],
        "observed_at_utc": observed_at_utc,
        "evidence": {"ref": evidence_ref, "sha256": evidence_sha256},
    }
