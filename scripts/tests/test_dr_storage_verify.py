"""Offline handoff tampering/ambiguity tests; no actual account or upload."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import dr_storage_verify as v
import dr_storage_probe as p
import dr_storage_trial as trial

PUBLISHED = ROOT / "runbooks/evidence/2026-11-12-LBT-60-stage2b-storage-tool/rehearsal"
SOURCE = "cac3d9e8e8fdf31343692a8042bfc4c321f9ed44"


class StorageVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "bundle"
        shutil.copytree(PUBLISHED, self.folder)
        self.trust = self.hash("artifact-index.json")

    def hash(self, name):
        return hashlib.sha256((self.folder / name).read_bytes()).hexdigest()

    def data(self, name):
        return json.loads((self.folder / name).read_bytes())

    def save(self, name, value):
        (self.folder / name).write_bytes(p.encoded(value))

    def reindex(self):
        index = self.data("artifact-index.json")
        for item in index["artifacts"]:
            raw = (self.folder/item["path"]).read_bytes()
            item.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        self.save("artifact-index.json", index)
        self.trust = self.hash("artifact-index.json")

    def verify(self):
        result = v.verify_bundle(self.folder, self.trust, SOURCE)
        self.assertEqual(result["execution_gate"], "HOLD")
        self.assertFalse(result["recovery_authorized"])
        self.assertFalse(result["cloud_verified"])
        self.assertFalse(result["independent_qa_verified"])
        self.assertEqual(result["remaining_not_verified"], p.UNVERIFIED)
        self.assertNotIn("SIMULATED_PRIVATE", json.dumps(result))
        return result

    def mutate_receipt(self, mutation):
        result = self.data("rehearsal.json")
        mutation(result)
        self.save("rehearsal.json", result)
        self.reindex()

    def test_published_bundle_verifies_without_network_or_writes_or_replaying_producer(self):
        before = {f.name: f.read_bytes() for f in self.folder.iterdir()}
        with patch("socket.create_connection", side_effect=AssertionError("NO_NETWORK")), patch.object(trial, "simulate", side_effect=AssertionError("NO_REPLAY")):
            result = self.verify()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["cases_checked"], 12)
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.folder.iterdir()})

    def test_regenerated_bundle_and_cli_site_packages_disabled(self):
        output = Path(self.temp.name) / "new"
        trial.rehearse(output, "b"*40, ROOT / "runbooks/inputs/dr-stage2b-storage.plan.json")
        digest = hashlib.sha256((output/"artifact-index.json").read_bytes()).hexdigest()
        command = [sys.executable, "-S", str(ROOT/"scripts/dr_storage_verify.py"), "--bundle", str(output),
                   "--index-sha256", digest, "--expected-source-commit", "b"*40]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "PASS")
        bad = subprocess.run(command + ["--live"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)

    def test_external_index_sha_cannot_be_replaced_by_self_consistent_new_index(self):
        original_trust = self.trust
        self.mutate_receipt(lambda r: r.update(extra="changed"))
        self.trust = original_trust
        self.assertEqual(self.verify()["reason_code"], "TRUSTED_INDEX_SHA_MISMATCH")

    def test_missing_or_changed_bytes_fail_without_reindex(self):
        (self.folder/"fixture.json").write_bytes(b"changed")
        self.assertEqual(self.verify()["reason_code"], "ARTIFACT_HASH_OR_SIZE_MISMATCH")
        (self.folder/"fixture.json").unlink()
        self.assertEqual(self.verify()["reason_code"], "EXACT_BUNDLE_FILES_REQUIRED")

    def test_extra_bundle_file_rejected(self):
        (self.folder/"unexpected.json").write_bytes(b"{}")
        self.assertEqual(self.verify()["reason_code"], "EXACT_BUNDLE_FILES_REQUIRED")

    def test_index_duplicate_paths_and_path_escape_are_rejected(self):
        original = self.data("artifact-index.json")
        for field, mutation in [("artifacts", "duplicate"), ("artifacts", "escape"), ("tool_sources", "duplicate")]:
            with self.subTest(field=field, mutation=mutation):
                index = copy.deepcopy(original)
                if mutation == "duplicate": index[field][1] = copy.deepcopy(index[field][0])
                else: index[field][0]["path"] = "../SIMULATED_PRIVATE"
                self.save("artifact-index.json", index)
                self.trust = self.hash("artifact-index.json")
                self.assertEqual(self.verify()["reason_code"], "INDEX_ENTRIES_INVALID")

    def test_bool_artifact_bytes_are_not_integer_counts(self):
        index = self.data("artifact-index.json")
        index["artifacts"][0]["bytes"] = True
        self.save("artifact-index.json", index)
        self.trust = self.hash("artifact-index.json")
        self.assertEqual(self.verify()["reason_code"], "ARTIFACT_HASH_OR_SIZE_MISMATCH")

    def test_float_fake_inventory_count_does_not_pass_as_integer(self):
        original = self.data("rehearsal.json")
        for value in (292.0, True, None):
            self.save("rehearsal.json", original)
            self.mutate_receipt(lambda r: r["main_fake_store_versions"][0].update(bytes=value))
            self.assertNotEqual(self.verify()["status"], "PASS")

    def test_tool_source_sha_mismatch_rejects(self):
        index = self.data("artifact-index.json")
        index["tool_sources"][0]["sha256"] = "0"*64
        self.save("artifact-index.json", index)
        self.trust = self.hash("artifact-index.json")
        self.assertEqual(self.verify()["reason_code"], "TOOL_SOURCE_MISMATCH")

    def test_json_duplicate_key_and_nonfinite_value_are_rejected(self):
        for raw, code in [(b'{"a":1,"a":2}', "DUPLICATE_JSON_KEY"), (b'{"a":NaN}', "NONFINITE_JSON")]:
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(v.Rejected, code): v.strict_json(raw)

    def test_expected_source_and_request_plan_bindings_must_match(self):
        self.assertEqual(v.verify_bundle(self.folder, self.trust, "b"*40)["reason_code"], "INDEX_BINDING_MISMATCH")
        request = self.data("request.json")
        request["plan_sha256"] = "0"*64
        self.save("request.json", request)
        self.reindex()
        self.assertEqual(self.verify()["reason_code"], "REQUEST_BINDING_MISMATCH")

    def test_enabled_plan_fails_even_with_reanchored_hashes(self):
        plan = self.data("plan.json")
        plan["execute_storage_writes"] = True
        self.save("plan.json", plan)
        request = self.data("request.json")
        request["plan_sha256"] = self.hash("plan.json")
        self.save("request.json", request)
        (self.folder/"fixture.json").write_bytes(p.fixture(request))
        self.reindex()
        self.assertEqual(self.verify()["reason_code"], "ENABLED_OR_INVALID_PLAN")

    def test_missing_duplicate_or_reordered_case_cannot_trust_all_matches_flag(self):
        original = self.data("rehearsal.json")
        for mutation in (lambda r: r["cases"].pop(), lambda r: r["cases"].__setitem__(1, copy.deepcopy(r["cases"][0])), lambda r: r["cases"].reverse()):
            self.save("rehearsal.json", original)
            self.mutate_receipt(mutation)
            self.assertNotEqual(self.verify()["status"], "PASS")

    def test_unknown_write_cannot_be_relabelled_success_or_retried(self):
        original = self.data("rehearsal.json")
        for mutation in (lambda r: r["cases"][8]["receipt"].update(status="PASS"),
                         lambda r: r["cases"][8]["receipt"]["calls"].append(copy.deepcopy(r["cases"][8]["receipt"]["calls"][0]))):
            self.save("rehearsal.json", original)
            self.mutate_receipt(mutation)
            self.assertNotEqual(self.verify()["status"], "PASS")

    def test_target_or_run_mismatch_rejected_after_hashes_are_reanchored(self):
        self.mutate_receipt(lambda r: r["cases"][0]["receipt"]["binding"].update(run_id="other-run"))
        self.assertEqual(self.verify()["reason_code"], "RECEIPT_BINDING_MISMATCH")

    def test_duplicate_attempt_id_and_bad_time_are_rejected(self):
        original = self.data("rehearsal.json")
        for mutation in (lambda r: r["cases"][1]["receipt"].update(attempt_id=r["cases"][0]["receipt"]["attempt_id"]),
                         lambda r: r["cases"][0]["receipt"].update(started_at_utc="2026-11-12T03:00:00+09:00"),
                         lambda r: r["cases"][1]["receipt"].update(started_at_utc="2020-01-01T00:00:00Z")):
            self.save("rehearsal.json", original)
            self.mutate_receipt(mutation)
            self.assertNotEqual(self.verify()["status"], "PASS")

    def test_hold_and_unverified_are_required_at_receipt_and_root(self):
        original = self.data("rehearsal.json")
        for mutation in (lambda r: r.update(execution_gate="GO"),
                         lambda r: r["cases"][0]["receipt"].update(cloud_verified=True),
                         lambda r: r["cases"][0]["receipt"].update(remaining_not_verified=[])):
            self.save("rehearsal.json", original)
            self.mutate_receipt(mutation)
            self.assertEqual(self.verify()["reason_code"], "SAFETY_BOUNDARY_CHANGED")

    def test_qa_original_version_and_sha_cannot_be_swapped(self):
        self.mutate_receipt(lambda r: r["cases"][3]["receipt"].update(version_id="mock-version-2"))
        self.assertEqual(self.verify()["reason_code"], "VERSION_OR_READBACK_MISMATCH")

    def test_corrupt_read_requires_actual_mismatch_hash_not_missing_evidence(self):
        original = self.data("rehearsal.json")
        mutations = [("readback_sha256", None), ("readback_sha256", "bad"), ("readback_bytes", None),
                     ("readback_bytes", True), ("readback_bytes", 0), ("readback_bytes", p.MAX_BYTES+1),
                     ("observed_encryption", None)]
        for field, value in mutations:
            with self.subTest(field=field, value=value):
                self.save("rehearsal.json", original)
                self.mutate_receipt(lambda r: r["cases"][10]["receipt"].update({field:value}))
                self.assertNotEqual(self.verify()["status"], "PASS")

    def test_conflict_readback_and_close_failure_require_complete_evidence(self):
        original = self.data("rehearsal.json")
        for field, value in (("readback_bytes", None), ("observed_encryption", None), ("body_close_failed", True)):
            self.save("rehearsal.json", original)
            self.mutate_receipt(lambda r: r["cases"][2]["receipt"].update({field:value}))
            self.assertNotEqual(self.verify()["status"], "PASS")

    def test_unc_path_rejected_before_any_filesystem_operation(self):
        with patch.object(Path, "lstat", side_effect=AssertionError("NO_REMOTE_IO")):
            result = v.verify_bundle("//server/SIMULATED_PRIVATE", self.trust, SOURCE)
        self.assertEqual(result["reason_code"], "LOCAL_PATH_REQUIRED")

    def test_file_and_parent_reparse_attributes_are_rejected(self):
        original = Path.lstat
        for target in (self.folder, self.folder.parent):
            def fake(path, **kwargs):
                if path == target: return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
                return original(path, **kwargs)
            with patch.object(Path, "lstat", fake):
                self.assertEqual(self.verify()["reason_code"], "LINK_OR_REPARSE_REJECTED")

    def test_oversize_and_malformed_input_do_not_escape_or_expose_contents(self):
        (self.folder/"artifact-index.json").write_bytes(b"x"*(p.MAX_BYTES+1))
        self.assertEqual(self.verify()["reason_code"], "FILE_SIZE_INVALID")
        (self.folder/"artifact-index.json").write_bytes(b"SIMULATED_PRIVATE")
        self.trust = self.hash("artifact-index.json")
        self.assertEqual(self.verify()["reason_code"], "BUNDLE_UNREADABLE_OR_MALFORMED")


if __name__ == "__main__":
    unittest.main()
