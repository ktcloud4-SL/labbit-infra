"""Only synthetic offline input; no AWS/DB interaction."""
import json
import unittest

from osaka_snapshot_adapter import adapt_preflight_record, adapt_target_identity
from preflight_contract import review

ACCOUNT = "000000000000"
RUN = "synthetic-run-02"
STAMP = "2026-11-10T02:40:00+00:00"
REF = "review-only/synthetic/inventory.json"


def snapshot(*, account=ACCOUNT, region="ap-northeast-3",
             identity_account=ACCOUNT, observed=STAMP):
    data = {
        "observed_at": observed,
        "request": {"account_id": account, "region": region,
                    "source_db_identifier": "seoul-source-fixture"},
        "identity": {"account_id": identity_account, "principal": "synthetic/fixture"},
        "checks": {"source_db": {"id": "seoul-source-fixture"}},
        "errors": [],
    }
    return json.dumps(data).encode("utf-8")


def transfer(raw):
    return adapt_preflight_record(raw, run_id=RUN, account_id=ACCOUNT, evidence_ref=REF)


class OsakaPrepareSnapshotAdapterTests(unittest.TestCase):
    def test_only_sts_identity_claim_can_be_imported(self):
        record = transfer(snapshot())
        self.assertEqual([item["check_id"] for item in record["checks"]], ["TARGET_IDENTITY"])
        self.assertEqual(record["checks"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(record["checks"][0]["probe_reason"], "STS_ACCOUNT_MATCH_ONLY_RESOURCE_IDS_NOT_VERIFIED")

        output = review(record, now_utc=STAMP, max_age_seconds=300)
        self.assertEqual(output["check_results"][0]["status"], "NOT_VERIFIED")
        self.assertEqual(output["check_results"][1]["reason_code"], "MISSING_CHECK")
        self.assertEqual(output["check_results"][2]["reason_code"], "MISSING_CHECK")
        self.assertEqual(output["contract_review"], "HOLD")
        self.assertEqual(output["execution_gate"], "HOLD")

    def test_account_mismatch_does_not_relabel_sts_claim_as_pass(self):
        for raw in (
            snapshot(account="111111111111"),
            snapshot(identity_account="111111111111"),
            snapshot(region="ap-northeast-2"),
        ):
            with self.subTest(raw=raw[:20]):
                row = transfer(raw)["checks"][0]
                self.assertEqual(row["status"], "NOT_VERIFIED")
                self.assertEqual(row["probe_reason"], "ACCOUNT_OR_REGION_MISMATCH")

    def test_absent_identity_is_not_verified(self):
        data = json.loads(snapshot())
        data.pop("identity")
        row = transfer(json.dumps(data).encode())["checks"][0]
        self.assertEqual(row["probe_reason"], "MISSING_IDENTITY_RECORD")
        self.assertEqual(row["status"], "NOT_VERIFIED")

    def test_duplicate_snapshot_json_keys_fail_closed(self):
        raw = b'{"request":{}, "identity":{}, "observed_at":"x", "identity":{}}'
        row = transfer(raw)["checks"][0]
        self.assertEqual(row["probe_reason"], "DUPLICATE_JSON_KEY")
        self.assertEqual(row["status"], "NOT_VERIFIED")

    def test_malformed_snapshot_and_too_large_input_fail_closed(self):
        for raw in (b"{bad", b"x" * (1024 * 1024 + 1), b""):
            with self.subTest(length=len(raw)):
                self.assertEqual(transfer(raw)["checks"][0]["status"], "NOT_VERIFIED")

    def test_missing_evidence_reference_not_a_pass(self):
        row = adapt_target_identity(snapshot(), run_id=RUN,
                                    account_id=ACCOUNT, evidence_ref="")
        self.assertEqual(row["probe_reason"], "NO_EVIDENCE_REFERENCE")
        self.assertEqual(row["status"], "NOT_VERIFIED")

    def test_stale_snapshot_cannot_pass_freshness_gate(self):
        record = transfer(snapshot(observed="2026-11-10T02:34:59+00:00"))
        output = review(record, now_utc=STAMP, max_age_seconds=300)
        self.assertEqual(output["check_results"][0]["reason_code"],
                         "STALE_OR_FUTURE_OBSERVATION")
        self.assertEqual(output["execution_gate"], "HOLD")

    def test_missing_observation_is_not_verified(self):
        row = transfer(snapshot(observed=""))["checks"][0]
        self.assertEqual(row["probe_reason"], "OBSERVED_AT_MISSING")
        self.assertEqual(row["status"], "NOT_VERIFIED")

    def test_sensitive_source_fields_not_returned(self):
        data = json.loads(snapshot())
        data["identity"]["principal"] = "SUPER_SECRET_TEST_MARKER"
        data["credentials"] = {"password": "OTHER_SECRET_TEST_MARKER"}
        output = transfer(json.dumps(data).encode())
        rendered = repr(output)
        self.assertNotIn("SUPER_SECRET_TEST_MARKER", rendered)
        self.assertNotIn("OTHER_SECRET_TEST_MARKER", rendered)
        self.assertNotIn("seoul-source-fixture", rendered)

    def test_legacy_source_db_is_not_osaka_replica_proof(self):
        record = transfer(snapshot())
        checked = {c["check_id"] for c in record["checks"]}
        self.assertNotIn("OSAKA_REPLICA_METADATA", checked)
        self.assertNotIn("DELIVERY_CONFIG", checked)


if __name__ == "__main__":
    unittest.main()
