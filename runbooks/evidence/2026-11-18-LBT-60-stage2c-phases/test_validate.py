"""Negative submitted-evidence examples; no provider calls or mutation."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import validate as v


class CleanupIdentityTests(unittest.TestCase):
    def tampered(self, edit, reason):
        original = v.ROOT
        # Hosted Windows TEMP may resolve through an alias/junction; keep ROOT canonical.
        with tempfile.TemporaryDirectory(dir=original.parent) as directory:
            parent = Path(directory).resolve()
            bundle = parent / original.name
            shutil.copytree(original, bundle, ignore=shutil.ignore_patterns("__pycache__"))
            # The check reads the adjacent accepted record after cleanup validation.
            shutil.copytree(original.parent / "2026-11-18-LBT-60-stage2a-accepted", parent / "2026-11-18-LBT-60-stage2a-accepted")
            path = bundle / "activation/cleanup.json"
            obj = json.loads(path.read_bytes())
            edit(obj)
            path.write_text(json.dumps(obj), encoding="utf-8")
            v.ROOT = bundle
            try:
                with self.assertRaisesRegex(ValueError, reason):
                    v.verify()
            finally:
                v.ROOT = original
                v.CHECKS.clear()

    def test_other_trial_uid_with_same_count_is_rejected(self):
        self.tampered(lambda x: x["deleted"][0].update(uid="other-trial-uid"), "app cleanup UID inventory")

    def test_different_resource_name_with_same_count_is_rejected(self):
        self.tampered(lambda x: x["deleted"][2].update(name="unrelated-service"), "app cleanup UID inventory")

    def test_resource_receipt_uid_must_match_observed_resource(self):
        self.tampered(lambda x: x["resource_receipts"][0].update(uid="other-observed-uid"), "cleanup resource receipt UID inventory")


if __name__ == "__main__":
    unittest.main()
