"""Evidence bytes are synthetic only. No remote store, AWS or DR actions."""
import copy
import hashlib
import unittest

from evidence_bundle import MAX_INLINE_BYTES, inspect_evidence_bundle
from preflight_contract import CHECK_SOURCES

NOW = "2026-11-10T02:40:00Z"
RUN = "synthetic-evidence-01"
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
    payload = {"run_id": RUN, "target": dict(TARGET), "checks": []}
    raw = {}
    for name, source in CHECK_SOURCES.items():
        content = ("synthetic-Evidence-" + name).encode("utf-8")
        raw[name] = content
        payload["checks"].append({
            "run_id": RUN, "target": dict(TARGET), "check_id": name,
            "source": source, "status": "PASS",
            "observed_at_utc": NOW,
            "evidence": {"ref": "synthetic/" + name,
                         "sha256": hashlib.sha256(content).hexdigest()},
        })
    return payload, raw


def inspect(payload=None, raw=None):
    if payload is None or raw is None:
        a, b = fixture()
        payload = a if payload is None else payload
        raw = b if raw is None else raw
    return inspect_evidence_bundle(payload, raw, now_utc=NOW,
                                   max_age_seconds=300)


class RunEvidenceBundleTests(unittest.TestCase):
    def test_matching_local_bytes_never_authorize_dr(self):
        result = inspect()
        self.assertEqual(result["contract_review"], "CLAIMS_COMPLETE_FOR_HUMAN_REVIEW")
        self.assertEqual(result["evidence_review"], "LOCAL_BYTES_MATCH_CLAIMS_ONLY")
        self.assertEqual([v["status"] for v in result["evidence_results"]], ["PASS"] * 3)
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertFalse(result["dr_approved"])
        self.assertFalse(result["evidence_provenance_verified"])

    def test_tampered_bytes_fail_and_hold(self):
        payload, raw = fixture()
        raw["TARGET_IDENTITY"] += b":tampered"
        result = inspect(payload, raw)
        self.assertEqual(result["evidence_results"][0]["status"], "FAIL")
        self.assertEqual(result["evidence_results"][0]["reason_code"],
                         "EVIDENCE_BYTE_DIGEST_MISMATCH")
        self.assertEqual(result["evidence_review"], "HOLD")

    def test_missing_bytes_not_verified_and_hold(self):
        payload, raw = fixture()
        del raw["OSAKA_REPLICA_METADATA"]
        result = inspect(payload, raw)
        self.assertEqual(result["evidence_results"][1]["status"], "NOT_VERIFIED")
        self.assertEqual(result["evidence_review"], "HOLD")

    def test_empty_bytes_and_nonbyte_are_not_verified(self):
        for value in (b"", "not-bytes", None, [], {}):
            with self.subTest(value=value):
                payload, raw = fixture()
                raw["DELIVERY_CONFIG"] = value
                result = inspect(payload, raw)
                self.assertEqual(result["evidence_results"][2]["status"], "NOT_VERIFIED")
                self.assertEqual(result["evidence_review"], "HOLD")

    def test_overlarge_inline_evidence_is_hold_without_hashing(self):
        payload, raw = fixture()
        raw["DELIVERY_CONFIG"] = b"X" * (MAX_INLINE_BYTES + 1)
        out = inspect(payload, raw)
        self.assertEqual(out["evidence_results"][2]["reason_code"],
                         "EVIDENCE_BYTES_EXCEED_OFFLINE_LIMIT")
        self.assertEqual(out["execution_gate"], "HOLD")

    def test_malformed_digest_hold(self):
        payload, raw = fixture()
        payload["checks"][0]["evidence"]["sha256"] = "not-a-digest"
        out = inspect(payload, raw)
        self.assertEqual(out["evidence_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(out["evidence_review"], "HOLD")

    def test_invalid_metadata_ref_keeps_contract_hold_even_when_bytes_match(self):
        payload, raw = fixture()
        payload["checks"][0]["evidence"]["ref"] = ""
        out = inspect(payload, raw)
        self.assertEqual(out["evidence_results"][0]["status"], "PASS")
        self.assertEqual(out["contract_review"], "HOLD")
        self.assertEqual(out["evidence_review"], "HOLD")

    def test_stale_observation_keeps_hold_even_when_bytes_match(self):
        payload, raw = fixture()
        payload["checks"][0]["observed_at_utc"] = "2026-11-10T02:34:59Z"
        out = inspect(payload, raw)
        self.assertEqual(out["evidence_results"][0]["status"], "PASS")
        self.assertEqual(out["contract_review"], "HOLD")
        self.assertEqual(out["evidence_review"], "HOLD")

    def test_other_run_evidence_claim_keeps_hold(self):
        payload, raw = fixture()
        payload["checks"][0]["run_id"] = "earlier-run"
        out = inspect(payload, raw)
        self.assertEqual(out["contract_review"], "HOLD")
        self.assertEqual(out["evidence_review"], "HOLD")

    def test_duplicate_or_missing_check_record_hold(self):
        for remove, duplicate in ((True, False), (False, True)):
            with self.subTest(remove=remove):
                payload, raw = fixture()
                if remove:
                    payload["checks"].pop(1)
                if duplicate:
                    payload["checks"].append(copy.deepcopy(payload["checks"][1]))
                out = inspect(payload, raw)
                self.assertEqual(out["evidence_results"][1]["reason_code"],
                                 "MISSING_OR_DUPLICATE_CHECK_RECORD")
                self.assertEqual(out["evidence_review"], "HOLD")

    def test_extra_unknown_evidence_hold(self):
        payload, raw = fixture()
        raw["UNRECOGNIZED"] = b"synthetic-extra"
        out = inspect(payload, raw)
        self.assertEqual(out["unrecognized_evidence_count"], 1)
        self.assertEqual(out["evidence_review"], "HOLD")

    def test_invalid_check_id_payload_never_crashes(self):
        payload, raw = fixture()
        payload["checks"].append({"check_id": ["TARGET_IDENTITY"]})
        out = inspect(payload, raw)
        self.assertEqual(out["contract_review"], "HOLD")
        self.assertEqual(out["execution_gate"], "HOLD")

    def test_no_raw_bytes_or_token_in_review_output(self):
        payload, raw = fixture()
        raw["TARGET_IDENTITY"] = b"SYNTHETIC_SECRET_PASSWORD_MARKER"
        payload["checks"][0]["evidence"]["ref"] = (
            "https://example.invalid/?token=SYNTHETIC_SECRET_URL_MARKER"
        )
        out = inspect(payload, raw)
        self.assertNotIn("SYNTHETIC_SECRET_PASSWORD_MARKER", repr(out))
        self.assertNotIn("SYNTHETIC_SECRET_URL_MARKER", repr(out))
        self.assertEqual(out["evidence_review"], "HOLD")


if __name__ == "__main__":
    unittest.main()
