"""Local handoff configuration/bytes; deliberately no cloud or credential lookup."""
import copy
import io
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import dr_precheck_readiness as r
from dr_precheck import contract as c, target_identity, workflow
from dr_precheck.storage import FileStore


class ReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'.local');cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        cls.plan=r.read_json(ROOT/'runbooks/inputs/dr-precheck-plan.example.json')
        cls.bundle=cls.root/'baseline'
        with patch.object(socket,'create_connection',side_effect=AssertionError('NO_NETWORK')), \
             patch.object(target_identity,'aws_client',side_effect=AssertionError('NO_AWS')):
            cls.result=r.prepare(cls.plan,cls.bundle,ROOT/'.local/lambda-sdk')

    def setUp(self):
        self.folder=self.root/self._testMethodName

    def clone(self):
        shutil.copytree(self.bundle,self.folder)
        # Derived deployment path intentionally binds the bundle to its original location.
        plan=r.read_json(self.folder/'plan.json')
        for name,value in r.documents(plan,self.folder).items():
            (self.folder/name).write_bytes(c.encoded(value))
        self.reseal()

    def reseal(self):
        path=self.folder/'readiness.json';record=r.read_json(path)
        record['files']={name:c.digest((self.folder/name).read_bytes()) for name in r.FILES}
        path.write_bytes(c.encoded(record))

    def test_prepare_has_no_live_side_effect_or_recovery_authorization(self):
        self.assertEqual(self.result['preparation_status'],'OFFLINE_BYTES_VERIFIED_ONLY')
        self.assertEqual(self.result['execution_gate'],'HOLD')
        self.assertIs(self.result['cloud_verified'],False)
        self.assertIs(self.result['recovery_authorized'],False)
        self.assertEqual(r.verify(self.bundle),self.result)

    def test_generated_requests_use_exact_shared_run_target_and_real_executor(self):
        plan=r.read_json(self.bundle/'plan.json')
        for filename in ('identity-request.json','replica-request.json','precheck-request.json'):
            value=r.read_json(self.bundle/filename)
            self.assertEqual(value['target'],plan['request']['target'])
            self.assertEqual(value['run_id'],plan['request']['run_id'])
        request=r.read_json(self.bundle/'precheck-request.json')
        self.assertNotIn('delivery_input',request)
        self.assertNotIn('delivery_plan',request)
        with tempfile.TemporaryDirectory() as directory:
            store=FileStore(directory);handle=workflow.begin(request,'offline',store)['run']
            delivery=workflow.check_and_record(handle,'DELIVERY_CONFIG',store)
            self.assertEqual(delivery['status'],'NOT_VERIFIED')
            self.assertEqual(workflow.finalize(handle,store)['report']['execution_gate'],'HOLD')

    def test_policies_are_read_only_and_match_target_without_secret_reads(self):
        policy=r.read_json(self.bundle/'aws-read-policy.json')
        actions=[a for item in policy['Statement'] for a in item['Action']]
        self.assertEqual(actions,['rds:DescribeDBInstances','eks:DescribeCluster','cloudwatch:GetMetricStatistics'])
        self.assertIn(self.plan['request']['target']['db_instance_id'],policy['Statement'][0]['Resource'])
        roles=r.read_json(self.bundle/'kubernetes-read-roles.json')
        for role in roles['items']:
            for rule in role['rules']:
                self.assertLessEqual(set(rule['verbs']),{'get','list'})
                self.assertNotIn('secrets',rule['resources'])

    def test_invalid_plan_never_reserves_output(self):
        for mutate in ('mode','region','account','active','policy','ttl','extra','credentials','kms','retention'):
            with self.subTest(mutate=mutate):
                plan=copy.deepcopy(self.plan);request=plan['request']
                if mutate=='mode':request['mode']='SIMULATION'
                elif mutate=='region':request['target']['region']='ap-northeast-2'
                elif mutate=='account':plan['delivery_plan']['account_id']='111111111111'
                elif mutate=='active':request['target']['stage']='active'
                elif mutate=='policy':request['replica_policy']['max_lag_seconds']=-1
                elif mutate=='ttl':request['max_age_seconds']=None
                elif mutate=='extra':plan['undocumented']=True
                elif mutate=='credentials':request['access_key']='DO_NOT_PRINT'
                elif mutate=='kms':plan['evidence_store']['kms_key_arn']='arn:aws:kms:ap-northeast-2:000000000000:key/wrong'
                else:plan['deployment']['log_retention_days']=365
                with self.assertRaises(Exception):r.prepare(plan,self.folder,ROOT/'.local/lambda-sdk')
                self.assertFalse(self.folder.exists())

    def test_existing_bundle_cannot_be_reused_or_overwritten(self):
        original=(self.bundle/'readiness.json').read_bytes()
        with self.assertRaises(FileExistsError):r.prepare(self.plan,self.bundle,ROOT/'.local/lambda-sdk')
        self.assertEqual((self.bundle/'readiness.json').read_bytes(),original)

    def test_invalid_sdk_is_rejected_before_output(self):
        with self.assertRaises(ValueError):r.prepare(self.plan,self.folder,self.root)
        self.assertFalse(self.folder.exists())

    def test_output_must_remain_under_ignored_local(self):
        with self.assertRaises(ValueError):r.prepare(self.plan,ROOT/'must-not-exist',ROOT/'.local/lambda-sdk')
        with self.assertRaises(ValueError):r.verify(ROOT/'.local')
        self.assertFalse((ROOT/'must-not-exist').exists())

    def test_missing_extra_or_partial_bundle_is_not_ready(self):
        self.clone();(self.folder/'readiness.json').unlink()
        with self.assertRaises(ValueError):r.verify(self.folder)

    def test_unexpected_bundle_file_is_rejected(self):
        self.clone()
        (self.folder/'unexpected.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):r.verify(self.folder)

    def test_partial_package_failure_leaves_no_completion_marker_or_overwrite(self):
        with patch.object(r.package,'build',side_effect=RuntimeError('SYNTHETIC_PACKAGE_FAILURE')):
            with self.assertRaises(RuntimeError):r.prepare(self.plan,self.folder,ROOT/'.local/lambda-sdk')
        self.assertTrue(self.folder.exists());self.assertFalse((self.folder/'readiness.json').exists())
        with self.assertRaises(ValueError):r.verify(self.folder)
        with self.assertRaises(FileExistsError):r.prepare(self.plan,self.folder,ROOT/'.local/lambda-sdk')

    def test_changed_request_bytes_fail_hash_verification(self):
        self.clone();(self.folder/'identity-request.json').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'BUNDLE_HASH_MISMATCH'):r.verify(self.folder)

    def test_rehashed_inconsistent_derived_request_is_still_rejected(self):
        self.clone();value=r.read_json(self.folder/'identity-request.json');value['target']['account_id']='111111111111'
        (self.folder/'identity-request.json').write_bytes(c.encoded(value));self.reseal()
        with self.assertRaisesRegex(ValueError,'BUNDLE_PLAN_OR_DERIVED_FILE_CHANGED'):r.verify(self.folder)

    def test_changed_or_forged_package_source_is_rejected(self):
        self.clone()
        with patch.object(Path,'read_bytes',autospec=True,side_effect=self.changed_source_reader(Path.read_bytes)):
            with self.assertRaisesRegex(ValueError,'PACKAGE_SOURCE_CHANGED'):r.verify(self.folder)

    def changed_source_reader(self,original):
        def read(path):
            return b'changed runtime' if path==ROOT/'aws/lambda/dr_precheck/delivery_adapter.py' else original(path)
        return read

    def test_package_manifest_or_zip_tampering_is_rejected(self):
        self.clone();path=self.folder/'lambda.zip.manifest.json';value=r.read_json(path,1024*1024)
        value['sdk_versions']['boto3']='0.0.0';path.write_bytes(c.encoded(value));self.reseal()
        with self.assertRaisesRegex(ValueError,'INVALID_PACKAGE_MANIFEST'):r.verify(self.folder)

    def rewrite_zip(self,transform):
        path=self.folder/'lambda.zip';temporary=self.folder/'new.zip'
        with zipfile.ZipFile(path) as source,zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as destination:
            for name in source.namelist():
                raw=transform(name,source.read(name))
                if raw is not None:destination.writestr(name,raw)
        temporary.replace(path)
        manifest=r.read_json(self.folder/'lambda.zip.manifest.json',1024*1024)
        with zipfile.ZipFile(path) as archive:manifest['source_sha256']={n:c.digest(archive.read(n)) for n in archive.namelist()}
        manifest['sha256']=c.digest(path.read_bytes())
        (self.folder/'lambda.zip.manifest.json').write_bytes(c.encoded(manifest));self.reseal()

    def test_code_only_zip_cannot_claim_vendored_sdk_after_consistent_rehash(self):
        self.clone();self.rewrite_zip(lambda name,raw:raw if name.startswith(('dr_precheck/','dr_preflight_contract/')) else None)
        with self.assertRaisesRegex(ValueError,'SDK_MEMBERS_MISSING'):r.verify(self.folder)

    def test_actual_distribution_version_must_match_manifest_pins(self):
        self.clone();self.rewrite_zip(lambda name,raw:raw.replace(b'Version: 1.43.127',b'Version: 0.0.0')
            if name=='boto3-1.43.127.dist-info/METADATA' else raw)
        with self.assertRaisesRegex(ValueError,'SDK_VERSION_MISMATCH'):r.verify(self.folder)

    def test_actual_sdk_module_version_must_match_distribution_metadata(self):
        self.clone();self.rewrite_zip(lambda name,raw:raw.replace(b'1.43.127',b'0.0.0') if name=='botocore/__init__.py' else raw)
        with self.assertRaisesRegex(ValueError,'SDK_VERSION_MISMATCH'):r.verify(self.folder)

    def test_gate_cannot_be_changed_to_go_even_after_rehash(self):
        self.clone();path=self.folder/'readiness.json';value=r.read_json(path);value['execution_gate']='GO'
        path.write_bytes(c.encoded(value))
        with self.assertRaisesRegex(ValueError,'INVALID_READINESS_RECORD'):r.verify(self.folder)

    def test_duplicate_json_and_nonfinite_policy_are_rejected(self):
        self.folder.mkdir()
        for raw in (b'{"mode":"READ_ONLY","mode":"SIMULATION"}',b'{"number":NaN}'):
            path=self.folder/'bad.json';path.write_bytes(raw)
            with self.assertRaises(ValueError):r.read_json(path)

    def test_cli_safe_failure_does_not_print_input_or_exception(self):
        self.folder.mkdir();path=self.folder/'bad.json';path.write_text('{"secret":"DO_NOT_PRINT"}',encoding='utf-8')
        output=io.StringIO()
        with patch('sys.stdout',output):
            code=r.main(['prepare','--plan',str(path),'--output',str(self.folder/'bundle'),'--sdk-dir',str(self.root)])
        self.assertEqual(code,2);self.assertNotIn('DO_NOT_PRINT',output.getvalue())
        self.assertEqual(json.loads(output.getvalue())['execution_gate'],'HOLD')

    def test_cli_verify_runs_in_clean_process_without_credentials_or_sdk_import(self):
        process=subprocess.run([sys.executable,'-I',str(ROOT/'scripts/dr_precheck_readiness.py'),
            'verify','--bundle',str(self.bundle)],capture_output=True,text=True,timeout=30)
        self.assertEqual(process.returncode,0,process.stderr)
        self.assertIs(json.loads(process.stdout)['live_read_performed'],False)


if __name__=='__main__':unittest.main()
