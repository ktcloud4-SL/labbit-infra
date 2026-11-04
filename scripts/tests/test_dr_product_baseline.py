import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dr_product_baseline as product
import generate_osaka_synthetic as synthetic


class ProductCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = self.root / "app"
        self.app.mkdir()
        self.sql = self.app / "db/migrations/000001_test.sql"
        self.sql.parent.mkdir(parents=True)
        self.sql.write_bytes(b"SELECT 1;\n")
        self.git("init", "--quiet")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "fixture")
        revision, migrations = synthetic.migration_baseline(self.app)
        self.candidate = {"schema_version": 1, "status": "CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE",
                          "execution_authorized": False, "app_revision": revision,
                          "backend_digest": "ghcr.io/ktcloud4-sl/backend@sha256:" + "a" * 64,
                          "migration_command": ["/app/labbit-migrate", "up"], "migrations": migrations}
        self.path = self.root / "candidate.json"
        self.write_candidate()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.app), *args], stderr=subprocess.PIPE)

    def write_candidate(self):
        self.path.write_text(json.dumps(self.candidate), encoding="utf-8", newline="\n")

    def generate(self, **kwargs):
        return synthetic.generate(self.app, self.root / "out", str(uuid.uuid4()), 3,
                                  "2026-11-05T00:00:00Z", product_baseline=self.path, **kwargs)

    def test_real_git_checkout_binds_digest_sql_bytes_and_candidate_without_db(self):
        document = self.generate()
        self.assertEqual(document["backend_digest"], self.candidate["backend_digest"])
        self.assertEqual(document["migrations"], self.candidate["migrations"])
        self.assertEqual(document["product_baseline_sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(document["baseline_status"], "CANDIDATE_REQUIRES_DEPLOYMENT_FREEZE")
        self.assertIn(document["app_revision"], (self.root / "out/seed.sql").read_text())

    def test_new_commit_with_identical_migrations_is_not_the_fixed_app(self):
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "--quiet", "-m", "different app")
        with self.assertRaises(ValueError):
            self.generate()
        self.assertFalse((self.root / "out").exists())

    def test_explicit_different_digest_is_not_silently_overridden(self):
        with self.assertRaises(ValueError):
            self.generate(backend_digest="ghcr.io/ktcloud4-sl/backend@sha256:" + "b" * 64)
        self.assertFalse((self.root / "out").exists())

    def test_missing_added_renamed_or_modified_migration_is_rejected_before_output(self):
        original = copy.deepcopy(self.candidate)
        for migrations in ([], original["migrations"] + [{"version": 2, "name": "000002_extra.sql", "checksum": "b" * 64}],
                           [{**original["migrations"][0], "name": "000001_other.sql"}],
                           [{**original["migrations"][0], "checksum": "b" * 64}]):
            self.candidate = {**original, "migrations": migrations}
            self.write_candidate()
            with self.subTest(migrations=migrations), self.assertRaises(ValueError):
                self.generate()
            self.assertFalse((self.root / "out").exists())

    def test_duplicate_versions_and_execution_approval_in_candidate_are_rejected(self):
        original = copy.deepcopy(self.candidate)
        for changes in ({"migrations": original["migrations"] * 2}, {"execution_authorized": True},
                        {"schema_version": True}, {"migration_command": ["/bin/sh", "-c", "arbitrary"]}):
            self.candidate = {**original, **changes}
            self.write_candidate()
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                product.load(self.path)

    def test_checked_in_candidate_is_byte_preserved_and_has_ten_fixed_migrations(self):
        candidate, _ = product.load(product.DEFAULT_BASELINE)
        self.assertEqual([m["version"] for m in candidate["migrations"]], list(range(1, 11)))
        self.assertEqual(candidate["app_revision"], "4d74a4a83307a9b55d7c1d644ee440da06b696b9")
        attributes = subprocess.check_output(
            ["git", "check-attr", "text", "filter", "ident", "working-tree-encoding", "--",
             "runbooks/inputs/seoul-dr-product-candidate.json"], cwd=product.DEFAULT_BASELINE.parents[2]).decode()
        self.assertEqual(attributes.count(": unset"), 4)


if __name__ == "__main__":
    unittest.main()
