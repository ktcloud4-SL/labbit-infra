"""Mutate isolated evidence copies; never calls AWS or operational helpers."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('followup_validator', ROOT / 'validate.py')
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class EvidenceRejectionTests(unittest.TestCase):
    def reject(self, path, mutate, *, integrity=False):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'evidence'
            shutil.copytree(ROOT, target, ignore=shutil.ignore_patterns('__pycache__'))
            file = target / path
            value = json.loads(file.read_text(encoding='utf-8'))
            mutate(value)
            file.write_text(json.dumps(value), encoding='utf-8')
            self.assertEqual(validator.validate(target, integrity=integrity)['state'], 'FAIL')

    def test_original_bundle(self):
        self.assertEqual(validator.validate()['state'], 'PASS')

    def test_missing_health_path(self):
        self.reject('http/http-recheck.json', lambda x: x['portforward'].pop())

    def test_http_failure(self):
        self.reject('http/http-recheck.json', lambda x: x['portforward'][0].update(http_status=503))

    def test_replacement_pod(self):
        self.reject('http/http-recheck.json', lambda x: x['portforward'][0].update(pod_uid='replacement'))

    def test_listener_left_open(self):
        self.reject('http/http-recheck.json', lambda x: x.update(ports_closed=False))

    def test_foreign_resource_deleted(self):
        self.reject('http/cleanup.json', lambda x: x['deleted'][0].update(uid='foreign'))

    def test_foreign_credential_deleted(self):
        self.reject('http/credential-cleanup.json', lambda x: x['entries'][-1].update(uid='foreign'))

    def test_hold_removed(self):
        self.reject('safety.json', lambda x: x.update(execution_gate='ALLOW'))

    def test_hash_tamper(self):
        self.reject('safety.json', lambda x: x.update(unrecorded=True), integrity=True)

    def test_null_replaced_with_zero(self):
        self.reject('replica/source-sql-20261118T065124Z.json',
                    lambda x: x['snapshots'][1]['replicas'][0].update(replay_lag_seconds=0))

    def check_escape(self, entry, *, resolved_escape=False, symlink=False):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            target = base / 'evidence'
            shutil.copytree(ROOT, target, ignore=shutil.ignore_patterns('__pycache__'))
            external = base / 'outside.txt'
            external.write_text('OUTSIDE_CONTENT_MUST_NOT_BE_READ', encoding='utf-8')
            path = target / 'escape.json'
            if symlink:
                try:
                    path.symlink_to(external)
                except OSError as exc:
                    self.skipTest('OS does not permit this user to create a symlink: ' + str(exc.errno))
            manifest_path = target / 'manifest.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest['files'].append({'file': entry, 'bytes': 0, 'sha256': '0' * 64})
            manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
            original_read = Path.read_bytes
            original_resolve = Path.resolve
            outside_reads = []

            def resolve(candidate, *args, **kwargs):
                if resolved_escape and candidate == path:
                    return external
                return original_resolve(candidate, *args, **kwargs)

            def read(candidate):
                if not resolve(candidate).is_relative_to(target.resolve()):
                    outside_reads.append(str(candidate))
                    raise AssertionError('OUTSIDE_READ_ATTEMPTED')
                return original_read(candidate)

            with mock.patch.object(Path, 'resolve', resolve), mock.patch.object(Path, 'read_bytes', read):
                report = validator.validate(target)
            self.assertEqual(report['state'], 'FAIL')
            self.assertTrue(any(c['name'] == 'safe_path:' + entry and not c['pass'] for c in report['checks']))
            self.assertEqual(outside_reads, [])

    def test_external_paths_are_rejected_without_read(self):
        for path in ['C:/Windows/win.ini', 'C:relative.txt', '../outside.txt', '/outside.txt', '\\\\host\\share\\file']:
            with self.subTest(path=path):
                self.check_escape(path)

    def test_resolved_escape_is_rejected_without_read(self):
        self.check_escape('escape.json', resolved_escape=True)

    def test_real_symlink_escape_is_rejected_without_read(self):
        self.check_escape('escape.json', symlink=True)

    def test_existing_input_escape_never_reads_external_text_or_bytes(self):
        for name in ['manifest.json', 'http/latest-observation.json',
                     'replica/source-sql-20261118T065124Z.json']:
            with self.subTest(path=name), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                target = base / 'evidence'
                shutil.copytree(ROOT, target, ignore=shutil.ignore_patterns('__pycache__'))
                external = base / 'outside.json'
                external.write_text('{}', encoding='utf-8')
                candidate = target / name
                original_resolve, original_bytes, original_text = Path.resolve, Path.read_bytes, Path.read_text
                reads = []

                def resolve(path, *args, **kwargs):
                    return external if path == candidate else original_resolve(path, *args, **kwargs)

                def guarded(method):
                    def read(path, *args, **kwargs):
                        if not resolve(path).is_relative_to(target.resolve()):
                            reads.append(str(path))
                            raise AssertionError('OUTSIDE_READ_ATTEMPTED')
                        return method(path, *args, **kwargs)
                    return read

                with mock.patch.object(Path, 'resolve', resolve), \
                        mock.patch.object(Path, 'read_bytes', guarded(original_bytes)), \
                        mock.patch.object(Path, 'read_text', guarded(original_text)):
                    self.assertEqual(validator.validate(target)['state'], 'FAIL')
                self.assertEqual(reads, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
