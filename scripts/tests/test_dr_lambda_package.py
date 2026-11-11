"""ZIP bytes/manifest consistency and isolated SDK import, no AWS operations."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import package_dr_precheck as p


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / '.local/package-regression' / uuid.uuid4().hex
        self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))

    def test_ci_workflow_parses_and_run_commands_are_strings(self):
        import yaml
        workflow = yaml.safe_load((ROOT / '.github/workflows/dr-preflight-contract-offline.yml').read_bytes())
        self.assertIn('pull_request', workflow['on'])
        steps = workflow['jobs']['offline-contract']['steps']
        self.assertTrue(all(isinstance(step['run'], str) for step in steps if 'run' in step))

    def test_manifest_hashes_exact_zip_bytes_even_if_source_changes(self):
        original = Path.read_bytes
        reads = {}
        def changing(path):
            if path.suffix != '.py': return original(path)
            reads[path] = reads.get(path, 0) + 1
            return original(path) if reads[path] == 1 else b'changed during build'
        with patch.object(Path, 'read_bytes', changing):
            result = p.build(self.folder / 'code.zip')
        manifest = json.loads(Path(result['manifest']).read_bytes())
        with zipfile.ZipFile(result['archive']) as archive:
            for name in archive.namelist():
                self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), manifest['source_sha256'][name])
        self.assertFalse(manifest['sdk_vendored'])
        self.assertEqual(manifest['sha256'], hashlib.sha256(Path(result['archive']).read_bytes()).hexdigest())
        with self.assertRaises(ValueError): p.build(self.folder / 'code.zip')

    def test_unpinned_or_missing_sdk_rejected_before_archive_created(self):
        self.folder.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, 'SDK_PINNED'):
            p.build(self.folder / 'bad.zip', self.folder)
        self.assertFalse((self.folder / 'bad.zip').exists())

    def test_vendored_sdk_zip_imports_without_local_site_packages(self):
        # CI and the documented test setup install this explicit, ignored fixture.
        sdk = ROOT / '.local/lambda-sdk'
        self.assertTrue(sdk.is_dir(), 'Install scripts/requirements-dr-lambda.txt into .local/lambda-sdk first')
        result = p.build(self.folder / 'sdk.zip', sdk)
        script = '''
import sys,json
sys.path.insert(0,sys.argv[1])
import boto3,botocore
from dr_precheck.handlers import check_handler, slack_notification_handler
from dr_precheck import replica_metadata, delivery_adapter, phase_delivery, slack_delivery
assert boto3.__version__=='1.43.127' and botocore.__version__=='1.43.127'
assert boto3.__file__.startswith(sys.argv[1]) and botocore.__file__.startswith(sys.argv[1])
assert callable(check_handler) and callable(replica_metadata.collect_replica_metadata)
assert callable(delivery_adapter.collect_and_judge)
assert callable(phase_delivery.collect_and_judge)
assert callable(slack_delivery.deliver) and callable(slack_notification_handler)
assert slack_notification_handler({},None)['status']=='DISABLED'
print('VENDORED_SDK_IMPORT_OK')
'''
        process = subprocess.run([sys.executable, '-I', '-c', script, result['archive']],
                                 capture_output=True, text=True, timeout=45)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn('VENDORED_SDK_IMPORT_OK', process.stdout)
        manifest = json.loads(Path(result['manifest']).read_bytes())
        with zipfile.ZipFile(result['archive']) as archive:
            self.assertEqual(set(archive.namelist()), set(manifest['source_sha256']))
            for name in archive.namelist():
                self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), manifest['source_sha256'][name])
                self.assertNotIn(Path(name).suffix, ('.pyd', '.so', '.dll', '.exe'))
        self.assertTrue(manifest['sdk_vendored'])


if __name__ == '__main__': unittest.main()
