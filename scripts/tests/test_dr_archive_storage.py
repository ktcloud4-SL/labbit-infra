import base64
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import dr_archive_storage as storage
import dr_cloudwatch_archive as core
import dr_cloudwatch_collector as collector
from dr_archive_journal import Journal, WindowsProtection
from test_dr_cloudwatch_collector import FakeProtection, SyntheticReader, request as collector_request, SCOPE

TIME = '2026-11-13T03:00:00Z'
STORE_TIME = '2026-11-13T03:02:00Z'
SOURCE = 'a'*40
ROLE_ID = 'AROA'+'B'*17


def package(live=False):
    r = collector_request(live); reader = SyntheticReader(r)
    if live: reader.representation = storage.SDK_REPRESENTATION
    request_raw = core.encode(r)
    binding = core.digest(SCOPE+b'\0'+request_raw)
    with tempfile.TemporaryDirectory() as tmp:
        with Journal(Path(tmp)/'collector', binding, FakeProtection(), create=True) as j:
            capture = collector.collect(SCOPE, request_raw, j, reader, live=live, clock=lambda:TIME)
    return storage.prepare_package(SCOPE, request_raw, capture, SOURCE, TIME, live=live)


def request(body, role='writer', *, live=False, manifest=None):
    p, binding = storage.validate_package(body, core.digest(body), live=live)
    return dict(schema='labbit.dr.archive-storage-request.v1', mode=('APPROVED_UPLOAD' if role=='writer' else 'APPROVED_READBACK') if live else 'SYNTHETIC',
        account_id=storage.ACCOUNT, region=storage.REGION, bucket='labbit-osaka-dr-evidence-'+storage.ACCOUNT,
        **binding, role=role, role_arn=f"arn:aws:iam::{storage.ACCOUNT}:role/labbit-dr-archive-{binding['collection_id']}-{role}",
        role_id=ROLE_ID if role=='writer' else 'AROA'+'C'*17, approval_reference='SYNTHETIC_NOT_APPROVAL',
        non_seoul_path_reference='SYNTHETIC_NOT_PROOF', owner_reference='SYNTHETIC_OWNER', budget_retention_reference='SYNTHETIC_POLICY',
        work_start_utc='2026-11-13T02:59:00Z', work_end_utc='2026-11-13T03:59:00Z', max_resume_age_seconds=1800,
        manifest_sha256=core.digest(manifest) if manifest else None, execute_aws_read=live,
        execute_upload=live and role=='writer', execute_delete=False, recovery_authorized=False, execution_gate='HOLD')


def identity(r):
    name=r['role_arn'].rsplit('/',1)[1]
    return dict(Account=storage.ACCOUNT, Arn=f'arn:aws:sts::{storage.ACCOUNT}:assumed-role/{name}/synthetic-session',
        UserId=r['role_id']+':synthetic-session', ResponseMetadata=dict(HTTPStatusCode=200,RequestId='synthetic-sts'))


class MemoryArchive:
    def __init__(self, r, body):
        self.r,self.body,self.calls,self.closed_body=r,body,[],None
        self.put_failure,self.get_failure,self.change=None,None,None
    def verify_identity(self):
        self.calls.append('STS');return identity(self.r)
    def put(self, raw):
        self.calls.append('PUT')
        if self.put_failure:raise RuntimeError(self.put_failure)
        if getattr(self,'interrupt_put',False):os._exit(91)
        return dict(VersionId='version-1',ServerSideEncryption='AES256',ResponseMetadata=dict(HTTPStatusCode=200,RequestId='synthetic-put'))
    def get(self, pinned):
        self.calls.append(('GET',pinned))
        if self.get_failure:raise RuntimeError(self.get_failure)
        self.closed_body=io.BytesIO(self.body)
        result=dict(Body=self.closed_body,VersionId=pinned,ContentLength=len(self.body),ContentType='application/json',ServerSideEncryption='AES256',
            LastModified=datetime(2026,11,13,3,1,tzinfo=timezone.utc),ResponseMetadata=dict(HTTPStatusCode=200,RequestId='synthetic-get'))
        if self.change:self.change(result)
        if result['Body'] is not self.closed_body:
            self.closed_body.close()
            self.closed_body=result['Body']
        return result
    def close(self):return dict(closed=True)


class Interrupted(BaseException):pass


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'writer';self.body=package();self.r=request(self.body);self.raw=core.encode(self.r)
        self.transport=MemoryArchive(self.r,self.body)
    def run_store(self, *, create=False, fault=lambda *_:None, journal_fault=lambda *_:None, transport=None, clock=lambda:STORE_TIME):
        binding=core.digest(self.raw+b'\0'+self.body)
        with Journal(self.path,binding,FakeProtection(),create=create,fault=journal_fault) as j:
            return storage.store(self.raw,j,transport or self.transport,package_raw=self.body,clock=clock,fault=fault)
    def stop(self, name):
        def hook(stage):
            if stage==name:raise Interrupted()
        return hook

    def test_writer_and_separate_qa_reader_end_to_end_preserve_hold(self):
        written=self.run_store(create=True)
        self.assertEqual(self.transport.calls,['STS','PUT',('GET','version-1')])
        manifest=core.encode(written['manifest']);r=request(self.body,'qa_reader',manifest=manifest);raw=core.encode(r)
        transport=MemoryArchive(r,self.body)
        with Journal(Path(self.tmp.name)/'qa',core.digest(raw+b'\0'+manifest),FakeProtection(),create=True) as j:
            result=storage.store(raw,j,transport,manifest_raw=manifest,clock=lambda:STORE_TIME)
        self.assertEqual(transport.calls,['STS',('GET','version-1')]);self.assertTrue(transport.closed_body.closed)
        self.assertEqual(result['receipt']['archive_sha256'],core.digest(self.body))
        for v in (result,written):
            self.assertEqual(v['receipt']['status'],'NOT_VERIFIED');self.assertEqual(v['receipt']['execution_gate'],'HOLD')
            self.assertFalse(v['receipt']['recovery_authorized']);self.assertFalse(v['receipt']['independent_qa_verified'])
    def test_completed_replay_has_zero_calls(self):
        a=self.run_store(create=True);self.transport.calls=[];b=self.run_store()
        self.assertEqual(a['manifest'],b['manifest']);self.assertEqual(self.transport.calls,[]);self.assertTrue(b['receipt']['local_replay_only'])
        self.assertEqual(a['receipt']['identity_attempts'],1);self.assertEqual(b['receipt']['identity_attempts'],1)
    def test_future_integrity_refuses_before_any_mutation(self):
        p=json.loads(self.body);p['integrity_checked_utc']='2099-01-01T00:00:00Z';self.body=core.encode(p)
        self.r=request(self.body);self.raw=core.encode(self.r);self.transport=MemoryArchive(self.r,self.body)
        with self.assertRaisesRegex(ValueError,'ARCHIVE_FUTURE_OBSERVATION'):self.run_store(create=True)
        self.assertEqual(self.transport.calls,[])
    def test_identity_budget_is_not_reset_by_resume(self):
        binding=core.digest(self.raw+b'\0'+self.body)
        with Journal(self.path,binding,FakeProtection(),create=True) as j:
            j.append('ARCHIVE_HEADER',dict(request_sha256=core.digest(self.raw),payload_sha256=core.digest(self.body),role='writer',started_utc=STORE_TIME))
            for _ in range(8):
                intent=j.append('IDENTITY_INTENT',dict(at_utc=STORE_TIME))
                j.append('IDENTITY',dict(at_utc=STORE_TIME,intent_seq=intent['seq'],response=identity(self.r)))
            with self.assertRaisesRegex(ValueError,'STORAGE_IDENTITY_LIMIT'):storage.store(self.raw,j,self.transport,package_raw=self.body,clock=lambda:STORE_TIME)
        self.assertEqual(self.transport.calls,[])
    def test_qa_future_manifest_refuses_before_identity(self):
        m=self.run_store(create=True)['manifest'];m['integrity_checked_utc']='2099-01-01T00:00:00Z';m['preserve_until_utc']='2099-02-01T00:00:00Z'
        raw_m=core.encode(m);r=request(self.body,'qa_reader',manifest=raw_m);raw=core.encode(r);t=MemoryArchive(r,self.body)
        with Journal(Path(self.tmp.name)/'qa-future',core.digest(raw+b'\0'+raw_m),FakeProtection(),create=True) as j:
            with self.assertRaisesRegex(ValueError,'ARCHIVE_FUTURE_OBSERVATION'):storage.store(raw,j,t,manifest_raw=raw_m,clock=lambda:STORE_TIME)
        self.assertEqual(t.calls,[])
    def test_put_result_resume_gets_pinned_version_without_another_put(self):
        with self.assertRaises(Interrupted):self.run_store(create=True,fault=self.stop('after_put_result'))
        self.transport.calls=[];self.run_store()
        self.assertEqual(self.transport.calls,['STS',('GET','version-1')])
    def test_read_result_resume_finalizes_without_any_calls(self):
        with self.assertRaises(Interrupted):self.run_store(create=True,fault=self.stop('after_read_result'))
        self.transport.calls=[];self.run_store();self.assertEqual(self.transport.calls,[])
    def test_unknown_intent_and_response_loss_hold_without_calls(self):
        for stage in ('after_identity_intent','after_put_intent','after_put_response','after_read_intent','after_read_response'):
            with self.subTest(stage=stage):
                self.path=Path(self.tmp.name)/stage
                with self.assertRaises(Interrupted):self.run_store(create=True,fault=self.stop(stage))
                self.transport.calls=[]
                with self.assertRaisesRegex(ValueError,'STORAGE_UNKNOWN_ATTEMPT_HOLD'):self.run_store()
                self.assertEqual(self.transport.calls,[])
    def test_provider_private_error_and_no_auto_retry(self):
        self.transport.put_failure='PRIVATE_PROVIDER_BODY'
        with self.assertRaisesRegex(ValueError,'^ARCHIVE_PUT_UNKNOWN_HOLD$'):self.run_store(create=True)
        self.transport.calls=[]
        with self.assertRaisesRegex(ValueError,'STORAGE_UNKNOWN_ATTEMPT_HOLD'):self.run_store()
        self.assertEqual(self.transport.calls,[])
    def test_precondition_denial_and_timeout_all_hold_without_auto_retry(self):
        for code in ('412','409','403','429','timeout-after-commit'):
            self.path=Path(self.tmp.name)/code;self.transport.put_failure=code
            with self.assertRaisesRegex(ValueError,'ARCHIVE_PUT_UNKNOWN_HOLD'):self.run_store(create=True)
            self.transport.calls=[]
            with self.assertRaisesRegex(ValueError,'STORAGE_UNKNOWN_ATTEMPT_HOLD'):self.run_store()
            self.assertEqual(self.transport.calls,[])
    def test_failure_before_put_intent_commit_performs_no_put(self):
        def fail(stage,kind):
            if stage=='before_commit' and kind=='PUT_INTENT':raise OSError('disk full')
        with self.assertRaises(OSError):self.run_store(create=True,journal_fault=fail)
        self.assertEqual(self.transport.calls,['STS'])
    def test_failure_saving_put_result_never_puts_again(self):
        def fail(stage,kind):
            if stage=='before_commit' and kind=='PUT_RESULT':raise OSError('disk full')
        with self.assertRaises(OSError):self.run_store(create=True,journal_fault=fail)
        self.transport.calls=[]
        with self.assertRaisesRegex(ValueError,'STORAGE_UNKNOWN_ATTEMPT_HOLD'):self.run_store()
        self.assertEqual(self.transport.calls,[])
    def test_body_hash_version_encryption_type_length_and_future_are_rejected_closed(self):
        changes=[lambda d:d.update(VersionId='other'),lambda d:d.update(ServerSideEncryption='aws:kms'),
            lambda d:d.update(ContentType='text/plain'),lambda d:d.update(ContentLength=True),
            lambda d:d.update(ContentLength=storage.MAX_PACKAGE+1),lambda d:d.update(Body=io.BytesIO(b'bad')),
            lambda d:d.update(LastModified=datetime(2027,1,1,tzinfo=timezone.utc))]
        for i,change in enumerate(changes):
            self.path=Path(self.tmp.name)/str(i);self.transport.change=change
            with self.assertRaises(ValueError):self.run_store(create=True)
            self.assertTrue(self.transport.closed_body.closed)
            self.transport.calls=[]
            with self.assertRaises(ValueError):self.run_store()
            self.assertEqual(self.transport.calls,[])
    def test_manifest_retention_uses_later_integrity_or_version(self):
        written=self.run_store(create=True)['manifest']
        self.assertEqual(written['preserve_until_utc'],'2026-12-13T03:01:00+00:00')
        value=json.loads(self.body);value['integrity_checked_utc']='2026-11-13T03:01:30Z';self.body=core.encode(value)
        self.r=request(self.body);self.raw=core.encode(self.r);self.transport=MemoryArchive(self.r,self.body);self.path=Path(self.tmp.name)/'later'
        self.assertEqual(self.run_store(create=True)['manifest']['preserve_until_utc'],'2026-12-13T03:01:30+00:00')
    def test_request_scope_and_source_binding_refuse_before_any_calls(self):
        for field,value in [('archive_id','other'),('collection_id','other'),('source_commit','b'*40),('scope_sha256','b'*64),('archive_sha256','b'*64)]:
            with self.subTest(field=field):
                self.path=Path(self.tmp.name)/field;bad=dict(self.r);bad[field]=value;self.raw=core.encode(bad);self.transport.calls=[]
                with self.assertRaises(ValueError):self.run_store(create=True)
                self.assertEqual(self.transport.calls,[])
    def test_expired_window_and_resume_age_refuse_before_calls(self):
        with self.assertRaises(Interrupted):self.run_store(create=True,fault=self.stop('after_put_result'))
        self.transport.calls=[]
        for later in ('2026-11-13T03:33:00Z','2026-11-13T05:00:00Z'):
            with self.assertRaises(ValueError):self.run_store(clock=lambda:later)
            self.assertEqual(self.transport.calls,[])
    def test_wrong_identity_never_puts_and_preserves_unknown(self):
        self.transport.verify_identity=lambda:dict(identity(self.r),Account='000000000000')
        with self.assertRaisesRegex(ValueError,'ARCHIVE_IDENTITY_UNKNOWN_HOLD'):self.run_store(create=True)
        self.assertEqual(self.transport.calls,[])
        with self.assertRaisesRegex(ValueError,'STORAGE_UNKNOWN_ATTEMPT_HOLD'):self.run_store()
    def test_package_tamper_and_synthetic_cannot_be_promoted_to_live(self):
        with self.assertRaises(ValueError):storage.validate_package(self.body+b' ',core.digest(self.body),live=False)
        with self.assertRaises(ValueError):storage.validate_package(self.body,core.digest(self.body),live=True)
        value=json.loads(self.body);value['collector_receipt']['recovery_authorized']=True
        with self.assertRaises(ValueError):storage.validate_package(core.encode(value),core.digest(core.encode(value)),live=False)
    def test_qa_requires_external_manifest_hash_and_exact_target(self):
        m=core.encode(self.run_store(create=True)['manifest']);r=request(self.body,'qa_reader',manifest=m)
        for key,value in [('version_id','other'),('preserve_until_utc','2026-11-13T03:00:00Z')]:
            bad=json.loads(m);bad[key]=value
            with self.assertRaises(ValueError):storage.validate_manifest(core.encode(bad),r['manifest_sha256'],r)
        bad=json.loads(m);bad['destination']['key']='outside'
        with self.assertRaises(ValueError):storage.validate_manifest(core.encode(bad),core.digest(core.encode(bad)),r)
    def test_manifest_identity_session_request_id_and_canonical_bytes(self):
        m=self.run_store(create=True)['manifest'];r=request(self.body,'qa_reader',manifest=core.encode(m))
        for field,value in [('user_id',ROLE_ID+':different-session'),('request_id','bad\nrequest')]:
            bad=deepcopy(m);bad['writer_identity'][field]=value;raw=core.encode(bad)
            with self.assertRaises(ValueError):storage.validate_manifest(raw,core.digest(raw),r)
        raw=json.dumps(m,indent=2).encode()
        with self.assertRaisesRegex(ValueError,'MANIFEST_CANONICAL_BYTES_REQUIRED'):storage.validate_manifest(raw,core.digest(raw),r)
    def test_completed_records_are_cross_checked_before_local_replay(self):
        self.run_store(create=True);binding=core.digest(self.raw+b'\0'+self.body)
        with Journal(self.path,binding,FakeProtection()) as original:rows=deepcopy(original.rows)
        for field,value in [('version_id','wrong'),('sha256','f'*64),('bytes',1)]:
            bad_path=Path(self.tmp.name)/('bad-'+field)
            with Journal(bad_path,binding,FakeProtection(),create=True) as other:
                for row in rows:
                    v=deepcopy(row['value'])
                    if row['kind']=='READ_RESULT':v[field]=value
                    other.append(row['kind'],v)
                self.transport.calls=[]
                with self.assertRaises(ValueError):storage.store(self.raw,other,self.transport,package_raw=self.body,clock=lambda:STORE_TIME)
                self.assertEqual(self.transport.calls,[])
    def test_subprocess_exit_after_put_response_record_never_duplicates_put(self):
        self.subprocess_exit('after_put_result')
        result=self.run_store();self.assertEqual(self.transport.calls,['STS',('GET','version-1')]);self.assertEqual(result['manifest']['version_id'],'version-1')
    def test_subprocess_exit_with_put_intent_holds(self):
        self.subprocess_exit('after_put_intent')
        with self.assertRaisesRegex(ValueError,'STORAGE_UNKNOWN_ATTEMPT_HOLD'):self.run_store()
        self.assertEqual(self.transport.calls,[])
    def subprocess_exit(self,stage):
        code="""import os,sys
from pathlib import Path
sys.path[:0]=[str(Path.cwd()/'scripts'),str(Path.cwd()/'scripts/tests')]
from test_dr_archive_storage import *
b=package();r=request(b);raw=core.encode(r)
def fault(stage):
    if stage==sys.argv[2]:os._exit(91)
with Journal(Path(sys.argv[1]),core.digest(raw+b'\\0'+b),FakeProtection(),create=True) as j:
    storage.store(raw,j,MemoryArchive(r,b),package_raw=b,clock=lambda:STORE_TIME,fault=fault)
"""
        completed=subprocess.run([sys.executable,'-c',code,str(self.path),stage],cwd=ROOT,capture_output=True)
        self.assertEqual(completed.returncode,91,completed.stderr.decode(errors='replace'))

    @unittest.skipUnless(os.name=='nt','Windows user DPAPI storage journal; synthetic data and injected transport only')
    def test_windows_dpapi_upload_journal_resume_with_synthetic_sdk_representation(self):
        b=package(True);r=request(b,live=True);raw=core.encode(r);binding=core.digest(raw+b'\0'+b);t=MemoryArchive(r,b)
        with Journal(self.path,binding,WindowsProtection(),create=True) as j:
            with self.assertRaises(Interrupted):storage.store(raw,j,t,package_raw=b,live=True,clock=lambda:STORE_TIME,fault=self.stop('after_put_result'))
        t.calls=[]
        with Journal(self.path,binding,WindowsProtection()) as j:storage.store(raw,j,t,package_raw=b,live=True,clock=lambda:STORE_TIME)
        self.assertEqual(t.calls,['STS',('GET','version-1')]);self.assertNotIn(b,(self.path/'journal.sqlite').read_bytes())


class SDKTests(unittest.TestCase):
    def setUp(self):
        self.body=package(True);self.r=request(self.body,live=True);self.raw=core.encode(self.r)
        self.credentials=dict(access_key_id='SYNTHETIC_ACCESS',secret_access_key='SYNTHETIC_SECRET',session_token='SYNTHETIC_TOKEN')
    def factory(self):
        t=storage.build_transport(self.raw,self.credentials);self.addCleanup(t.close);return t
    def test_factory_ignores_ambient_configuration_and_does_not_call_network(self):
        with patch.dict(os.environ,{'AWS_PROFILE':'MISSING','AWS_ENDPOINT_URL':'https://invalid.example','HTTPS_PROXY':'https://invalid.example','AWS_CA_BUNDLE':'MISSING'}):t=self.factory()
        for service,client in [('sts',t.sts),('s3',t.s3)]:
            self.assertEqual(client.meta.endpoint_url,f'https://{service}.{storage.REGION}.amazonaws.com')
            self.assertEqual(client.meta.config.retries['total_max_attempts'],1);self.assertEqual(client.meta.config.proxies,{})
            self.assertIs(client._endpoint.http_session._verify,True)
    def test_no_credentials_and_synthetic_request_never_create_sdk(self):
        with self.assertRaises(ValueError):storage.build_transport(self.raw,{})
        bad=dict(self.r,mode='DISABLED',execute_upload=False)
        with patch.object(storage,'WindowsProtection',side_effect=AssertionError('no OS call')),patch.object(storage,'build_transport',side_effect=AssertionError('no SDK')):
            with self.assertRaises(ValueError):storage.store_live(core.encode(bad),'unused',self.credentials,package_raw=self.body)
    def test_committed_disabled_templates_cannot_create_clients_or_journals(self):
        for role in ('writer','qa-reader'):
            raw=(ROOT/f'runbooks/inputs/dr-cloudwatch-archive-{role}.request.example.json').read_bytes()
            with patch.object(storage,'WindowsProtection',side_effect=AssertionError('no OS')),patch.object(storage,'build_transport',side_effect=AssertionError('no SDK')):
                with self.assertRaises(ValueError):storage.store_live(raw,'unused',self.credentials,package_raw=self.body)
    def test_direct_operations_require_identity_and_writer_has_only_one_attempt(self):
        t=self.factory()
        with patch.object(t.s3,'put_object',side_effect=RuntimeError('PRIVATE')) as put:
            with self.assertRaises(ValueError):t.put(self.body)
            t.identity_ok=True
            with self.assertRaisesRegex(ValueError,'^ARCHIVE_PUT_OUTCOME_UNKNOWN$'):t.put(self.body)
            with self.assertRaises(ValueError):t.put(self.body)
            self.assertEqual(put.call_count,1)
    def test_sdk_stubber_exact_put_get_and_durable_runner(self):
        from botocore.stub import Stubber
        t=self.factory();d=storage.destination(self.r);body=io.BytesIO(self.body)
        params=dict(Bucket=d['bucket'],Key=d['key'],ExpectedBucketOwner=storage.ACCOUNT)
        with Stubber(t.sts) as sts,Stubber(t.s3) as s3,tempfile.TemporaryDirectory() as tmp:
            sts.add_response('get_caller_identity',identity(self.r),{})
            s3.add_response('put_object',dict(VersionId='version-1',ServerSideEncryption='AES256',ResponseMetadata=dict(HTTPStatusCode=200,RequestId='stub-put')),
                dict(params,Body=self.body,ContentType='application/json',ServerSideEncryption='AES256',IfNoneMatch='*'))
            s3.add_response('get_object',dict(Body=body,VersionId='version-1',ContentLength=len(self.body),ContentType='application/json',ServerSideEncryption='AES256',
                LastModified=datetime(2026,11,13,3,1,tzinfo=timezone.utc),ResponseMetadata=dict(HTTPStatusCode=200,RequestId='stub-get')),dict(params,VersionId='version-1'))
            with Journal(Path(tmp)/'sdk',core.digest(self.raw+b'\0'+self.body),FakeProtection(),create=True) as j:
                result=storage.store(self.raw,j,t,package_raw=self.body,live=True,clock=lambda:STORE_TIME)
            self.assertEqual(result['manifest']['version_id'],'version-1');self.assertTrue(body.closed)
            sts.assert_no_pending_responses();s3.assert_no_pending_responses()
    def test_qa_role_never_puts_and_requires_pinned_version(self):
        r=dict(self.r,role='qa_reader',role_arn=self.r['role_arn'].replace('-writer','-qa_reader'),mode='APPROVED_READBACK',execute_upload=False,manifest_sha256='a'*64)
        t=storage.build_transport(core.encode(r),self.credentials);self.addCleanup(t.close);t.identity_ok=True
        with patch.object(t.s3,'put_object') as put,patch.object(t.s3,'get_object') as get:
            with self.assertRaises(ValueError):t.put(self.body)
            with self.assertRaises(ValueError):t.get('null')
            put.assert_not_called();get.assert_not_called()
    def test_sdk_body_cannot_widen_hash_binding(self):
        t=self.factory();t.identity_ok=True
        with patch.object(t.s3,'put_object') as put:
            with self.assertRaises(ValueError):t.put(self.body+b' ')
            put.assert_not_called()
    def test_real_sdk_serialization_passes_wire_guards_with_in_process_http(self):
        from botocore.awsrequest import AWSResponse
        class Raw(io.BytesIO):
            def stream(self,*_a,**_k):yield self.read()
        t=self.factory();seen=[]
        def sts_send(req):
            seen.append(req.method)
            who=identity(self.r)
            xml=(f'<GetCallerIdentityResponse xmlns="https://sts.amazonaws.com/doc/2011-06-15/"><GetCallerIdentityResult><Arn>{who["Arn"]}</Arn><UserId>{who["UserId"]}</UserId><Account>{storage.ACCOUNT}</Account></GetCallerIdentityResult><ResponseMetadata><RequestId>mock-sts</RequestId></ResponseMetadata></GetCallerIdentityResponse>').encode()
            return AWSResponse(req.url,200,{'content-type':'text/xml'},Raw(xml))
        def s3_send(req):
            seen.append(req.method)
            headers={'x-amz-request-id':'mock-s3','x-amz-version-id':'version-1','x-amz-server-side-encryption':'AES256'}
            if req.method=='PUT':
                wire_body=req.body.read()
                # The pinned SDK adds AWS checksum chunk framing by default.
                if req.headers.get('Content-Encoding') in ('aws-chunked',b'aws-chunked'):
                    wire_body=wire_body.split(b'\r\n',1)[1][:len(self.body)]
                self.assertEqual(wire_body,self.body)
                return AWSResponse(req.url,200,headers,Raw(b''))
            self.assertIn('versionId=version-1',req.url)
            headers.update({'content-length':str(len(self.body)),'content-type':'application/json','last-modified':'Fri, 13 Nov 2026 03:01:00 GMT'})
            return AWSResponse(req.url,200,headers,Raw(self.body))
        with patch.object(t.sts._endpoint.http_session,'send',side_effect=sts_send),patch.object(t.s3._endpoint.http_session,'send',side_effect=s3_send),patch('socket.create_connection',side_effect=AssertionError('NO_NETWORK')),tempfile.TemporaryDirectory() as tmp:
            with Journal(Path(tmp)/'sdk-http',core.digest(self.raw+b'\0'+self.body),FakeProtection(),create=True) as j:
                result=storage.store(self.raw,j,t,package_raw=self.body,live=True,clock=lambda:STORE_TIME)
        self.assertEqual(seen,['POST','PUT','GET']);self.assertEqual(result['manifest']['version_id'],'version-1')
    def test_real_sdk_redirect_503_and_timeout_never_send_twice(self):
        from botocore.awsrequest import AWSResponse
        from botocore.exceptions import ReadTimeoutError
        class Raw(io.BytesIO):
            def stream(self,*_a,**_k):yield self.read()
        for status in (301,503,'timeout'):
            t=self.factory();t.identity_ok=True
            response=AWSResponse(t.s3.meta.endpoint_url,int(status) if isinstance(status,int) else 200,
                {'x-amz-request-id':'mock-error','x-amz-bucket-region':'ap-northeast-2'},Raw(b'<Error><Code>PermanentRedirect</Code><Region>ap-northeast-2</Region></Error>'))
            kwargs={'side_effect':ReadTimeoutError(endpoint_url='PRIVATE')} if status=='timeout' else {'return_value':response}
            with patch.object(t.s3._endpoint.http_session,'send',**kwargs) as send,patch('socket.create_connection',side_effect=AssertionError('NO_NETWORK')):
                with self.assertRaisesRegex(ValueError,'^ARCHIVE_PUT_OUTCOME_UNKNOWN$'):t.put(self.body)
                self.assertEqual(send.call_count,1)
                with self.assertRaises(ValueError):t.put(self.body)
                self.assertEqual(send.call_count,1)
    def test_wire_rejects_wrong_host_prefix_version_and_missing_conditions(self):
        t=self.factory();d=storage.destination(self.r);t.operation='PUT'
        url=f"https://{d['bucket']}.s3.{storage.REGION}.amazonaws.com/{d['key']}"
        headers={'x-amz-expected-bucket-owner':storage.ACCOUNT,'If-None-Match':'*','x-amz-server-side-encryption':'AES256'}
        t.wire(SimpleNamespace(method='PUT',url=url,headers=headers))
        for bad in [dict(url=url.replace(d['key'],'outside')),dict(url=url+'?versionId=v'),dict(url=url.replace('.amazonaws.com','.invalid.example')),
                    dict(headers={}),dict(method='DELETE')]:
            with self.assertRaises(ValueError):t.wire(SimpleNamespace(**dict(dict(method='PUT',url=url,headers=headers),**bad)))
        t.operation='GET';t.expected_version='v'
        with self.assertRaises(ValueError):t.wire(SimpleNamespace(method='GET',url=url+'?versionId=other',headers=headers))


if __name__=='__main__':unittest.main()
