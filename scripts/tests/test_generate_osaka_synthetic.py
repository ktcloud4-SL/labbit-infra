import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
SPEC = importlib.util.spec_from_file_location("synthetic", Path(__file__).resolve().parents[1] / "generate_osaka_synthetic.py")
synthetic = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(synthetic)
TIME = "2026-11-05T00:00:00Z"


class GenerationTests(unittest.TestCase):
    def test_deterministic_ids_and_tenant_relations(self):
        run = str(uuid.uuid4())
        first = synthetic.fixture(run, 3, TIME)
        self.assertEqual(first, synthetic.fixture(run, 3, TIME))
        self.assertEqual(first["counts"], {"organizations": 1, "users": 4, "classes": 1, "class_memberships": 4})
        self.assertEqual({row["organization_id"] for row in first["rows"]["users"]}, {first["fixture_id"]})
        self.assertNotEqual(first["fixture_id"], synthetic.fixture(str(uuid.uuid4()), 3, TIME)["fixture_id"])

    def test_invalid_inputs(self):
        for run, count, moment in [("not-a-uuid", 3, TIME), (str(uuid.UUID(int=0)), 3, TIME),
                                   (str(uuid.uuid4()), 0, TIME), (str(uuid.uuid4()), 101, TIME),
                                   (str(uuid.uuid4()), 1, "2026-11-05T00:00:00"),
                                   (str(uuid.uuid4()), 1, "2026-11-05T09:00:00+09:00")]:
            with self.subTest(run=run, count=count, moment=moment), self.assertRaises(ValueError):
                synthetic.fixture(run, count, moment)

    def test_generator_only_runs_read_only_git_commands(self):
        calls = []
        def git_only(command, **kwargs):
            calls.append(command)
            self.assertEqual(command[0], "git")
            args = command[3:]
            if args[0] == "rev-parse":
                return b"a" * 40 + b"\n"
            if args[0] == "ls-tree":
                return b"db/migrations/000001_test.sql\n"
            if args[0] == "status":
                return b""
            if args[0] == "show":
                return b"BEGIN;\nSELECT 1;\nCOMMIT;\n"
            self.fail("Unexpected command: " + repr(command))
        with tempfile.TemporaryDirectory() as temp, patch.object(subprocess, "check_output", git_only):
            source = Path(temp) / "db/migrations/000001_test.sql"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"BEGIN;\r\nSELECT 1;\r\nCOMMIT;\r\n")
            output = Path(temp) / "package"
            document = synthetic.generate(Path(temp), output, str(uuid.uuid4()), 3, TIME)
            self.assertIsNone(document["backend_digest"])
            self.assertEqual(set(p.name for p in output.iterdir()), {"manifest.json", "seed.sql", "verify.sql", "cleanup.sql"})
            self.assertTrue(calls)
            with self.assertRaises(FileExistsError):
                synthetic.generate(Path(temp), output, str(uuid.uuid4()), 3, TIME)

    def test_rejects_dirty_migrations_before_output(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(synthetic, "git", side_effect=[
                b"a" * 40, b"db/migrations/000001_test.sql", b"BEGIN;\nSELECT 1;\nCOMMIT;\n"]):
            source = Path(temp) / "db/migrations/000001_test.sql"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"BEGIN;\nSELECT 2;\nCOMMIT;\n")
            output = Path(temp) / "package"
            with self.assertRaises(ValueError):
                synthetic.generate(Path(temp), output, str(uuid.uuid4()), 1, TIME)
            self.assertFalse(output.exists())

    def test_rejects_mutable_or_wrong_backend_image(self):
        with tempfile.TemporaryDirectory() as temp:
            for digest in ("latest", "ghcr.io/ktcloud4-sl/backend:sha-123", "elsewhere@sha256:" + "a" * 64):
                with self.subTest(digest=digest), self.assertRaises(ValueError):
                    synthetic.generate(Path(temp), Path(temp) / "package", str(uuid.uuid4()), 1, TIME, digest)


if __name__ == "__main__":
    unittest.main()
