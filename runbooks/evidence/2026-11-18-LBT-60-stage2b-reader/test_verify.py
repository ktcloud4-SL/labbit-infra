"""Reject incomplete inventories and reads through an escaped local path."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
import verify


class SubmittedEvidenceBoundaries(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'bundle'
        shutil.copytree(verify.ROOT, self.root, ignore=shutil.ignore_patterns('__pycache__'))

    def change_manifest(self, edit):
        path = self.root / 'manifest.json'
        value = json.loads(path.read_bytes())
        edit(value['files'])
        path.write_text(json.dumps(value), encoding='utf-8')

    def test_missing_artifact_rejected(self):
        self.change_manifest(lambda entries: entries.pop(0))
        with self.assertRaisesRegex(ValueError, 'manifest completeness'):
            verify.verify(self.root)

    def test_duplicate_artifact_rejected(self):
        self.change_manifest(lambda entries: entries.append(entries[0]))
        with self.assertRaisesRegex(ValueError, 'duplicate manifest path'):
            verify.verify(self.root)

    def test_unlisted_file_rejected(self):
        (self.root / 'unlisted.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'manifest completeness'):
            verify.verify(self.root)

    def assert_escaped_read_blocked(self, relative):
        target = self.root / relative
        outside = self.root.parent / 'outside-secret.json'
        resolve = Path.resolve
        read_bytes = Path.read_bytes
        outside_reads = []

        def resolve_spy(path, *args, **kwargs):
            return outside if path == target else resolve(path, *args, **kwargs)

        def read_spy(path):
            if path == outside:
                outside_reads.append(path)
                raise AssertionError('external bytes must never be read')
            return read_bytes(path)

        with patch.object(Path, 'resolve', resolve_spy), patch.object(Path, 'read_bytes', read_spy):
            with self.assertRaisesRegex(ValueError, 'outside bundle'):
                verify.verify(self.root)
        self.assertEqual(outside_reads, [])

    def test_manifest_escaped_path_blocked_before_read(self):
        self.assert_escaped_read_blocked('manifest.json')

    def test_raw_escaped_path_blocked_before_read(self):
        self.assert_escaped_read_blocked('raw/LBT60_Stage2B_QA_Result.json')

    def test_semantic_json_escaped_path_blocked_before_read(self):
        self.assert_escaped_read_blocked('traceability.json')

    def test_real_symlink_escape_blocked(self):
        target = self.root / 'manifest.json'
        outside = self.root.parent / 'outside.json'
        outside.write_bytes(target.read_bytes())
        target.unlink()
        try:
            target.symlink_to(outside)
        except OSError:
            self.skipTest('host does not permit symlink creation')
        with self.assertRaisesRegex(ValueError, 'outside bundle'):
            verify.verify(self.root)


if __name__ == '__main__':
    unittest.main()
