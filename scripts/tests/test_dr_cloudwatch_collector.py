import base64
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import dr_cloudwatch_archive as core
import dr_cloudwatch_collector as collector
from dr_archive_journal import Journal, WindowsProtection

SCOPE = (ROOT/'runbooks/inputs/dr-cloudwatch-archive.plan.json').read_bytes()
ROLE_ID = 'AROA' + 'A'*17
TIME = '2026-11-13T03:00:00Z'


def request(live=False):
    return dict(schema='labbit.dr.cloudwatch-collector-request.v1', scope_sha256=core.digest(SCOPE),
        collection_id='offline01', collector_role_arn='arn:aws:iam::299311846289:role/labbit-dr-archive-offline01-collector',
        collector_role_id=ROLE_ID, read_approval_reference='SYNTHETIC_NOT_APPROVAL',
        local_storage_approval_reference='SYNTHETIC_NOT_APPROVAL', non_seoul_path_reference='SYNTHETIC_NOT_PROOF',
        work_start_utc='2026-11-13T02:59:00Z', work_end_utc='2026-11-13T03:59:00Z', max_resume_age_seconds=1800,
        mode='APPROVED_READ' if live else 'SYNTHETIC', execute_aws_read=live, execute_upload=False, execute_delete=False,
        recovery_authorized=False, execution_gate='HOLD')


class Tick:
    def __init__(self): self.value = datetime(2026, 11, 13, 3, tzinfo=timezone.utc)
    def __call__(self):
        self.value += timedelta(microseconds=1)
        return self.value.isoformat()


class FakeProtection:
    """Reversible authenticated TEST ENVELOPE, not encryption for real data."""
    def seal(self, raw, context):
        return hmac.digest(b'SYNTHETIC_KEY', context+raw, 'sha256') + base64.b64encode(raw)
    def open(self, raw, context):
        value = base64.b64decode(raw[32:], validate=True)
        if not hmac.compare_digest(raw[:32], hmac.digest(b'SYNTHETIC_KEY', context+value, 'sha256')):
            raise ValueError('FAKE_AUTH_REJECTED')
        return value
    def directory(self, path, *, create):
        if os.name != 'nt':
            if create: os.chmod(path, 0o700)
            if path.stat().st_mode & 0o077: raise ValueError('PRIVATE_MODE_REQUIRED')
    def file(self, path, *, create):
        if os.name != 'nt':
            if create: os.chmod(path, 0o600)
            if path.stat().st_mode & 0o077: raise ValueError('PRIVATE_MODE_REQUIRED')


class SyntheticReader(core.MemoryLogs):
    representation = 'SYNTHETIC_ONLY'
    def __init__(self, req=None):
        super().__init__(json.loads(SCOPE)); self.req = req or request()
        self.calls, self.identities = [], 0
    def identity(self):
        self.identities += 1
        name = self.req['collector_role_arn'].rsplit('/', 1)[1]
        return dict(Account='299311846289', Arn=f'arn:aws:sts::299311846289:assumed-role/{name}/mock-session',
            UserId=ROLE_ID+':mock-session', ResponseMetadata=dict(HTTPStatusCode=200, RequestId='synthetic-sts'))
    def __call__(self, op, params):
        self.calls.append((op, deepcopy(params)))
        return super().__call__(op, params)


class Interruption(BaseException): pass


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'capture'
        self.req = request(); self.raw = core.encode(self.req)
        self.binding = core.digest(SCOPE+b'\0'+self.raw)
    def open(self, create=False, fault=lambda *_:None):
        return Journal(self.path, self.binding, FakeProtection(), create=create, fault=fault)
    def run_collect(self, create=False, reader=None, fault=lambda *_:None, clock=lambda:TIME):
        reader = reader or SyntheticReader(self.req)
        with self.open(create) as journal:
            return collector.collect(SCOPE, self.raw, journal, reader, clock=clock, fault=fault)

    def test_normal_capture_matches_core_and_safety(self):
        value = self.run_collect(create=True)
        archive = core.encode(value['archive'])
        self.assertEqual(core.verify(archive, core.digest(archive), core.digest(SCOPE))['status'], 'PASS_SCOPED')
        self.assertEqual(value['receipt']['pages'], 5)
        self.assertEqual(value['receipt']['log_calls_this_session'], 5)
        self.assertEqual(value['receipt']['execution_gate'], 'HOLD')
        self.assertEqual(len(value['receipt']['remaining_not_verified']), 4)

    def test_advancing_clock_capture_is_replay_verifiable(self):
        value = self.run_collect(create=True, clock=Tick())
        self.run_collect(clock=Tick())
        raw = core.encode(value['archive'])
        self.assertEqual(core.verify(raw, core.digest(raw), core.digest(SCOPE))['status'], 'PASS_SCOPED')

    def test_resume_after_each_committed_page_fetches_only_missing_responses(self):
        for stop in range(1, 6):
            with self.subTest(stop=stop), tempfile.TemporaryDirectory() as folder:
                self.path = Path(folder)/'capture'; reader = SyntheticReader(); pages = 0
                def fault(point):
                    nonlocal pages
                    if point == 'after_page':
                        pages += 1
                        if pages == stop: raise Interruption()
                with self.assertRaises(Interruption): self.run_collect(create=True, reader=reader, fault=fault)
                newer = SyntheticReader(); value = self.run_collect(reader=newer)
                self.assertEqual(len(reader.calls), stop)
                self.assertEqual(len(newer.calls), 5-stop)
                self.assertEqual(newer.identities, 1 if stop < 5 else 0)
                self.assertEqual(value['receipt']['pages'], 5)

    def test_completed_reopen_has_no_identity_or_log_calls(self):
        first = self.run_collect(create=True); reader = SyntheticReader()
        second = self.run_collect(reader=reader)
        self.assertEqual(first['archive'], second['archive'])
        self.assertEqual(reader.calls, []); self.assertEqual(reader.identities, 0)

    def test_unknown_intent_never_auto_retries(self):
        for point in ('after_identity_intent', 'after_intent', 'after_response'):
            with self.subTest(point=point), tempfile.TemporaryDirectory() as folder:
                self.path = Path(folder)/'capture'
                def fault(found):
                    if found == point: raise Interruption()
                with self.assertRaises(Interruption): self.run_collect(create=True, fault=fault)
                reader = SyntheticReader()
                with self.assertRaisesRegex(ValueError, 'UNKNOWN_ATTEMPT'): self.run_collect(reader=reader)
                self.assertEqual((reader.identities, reader.calls), (0, []))

    def test_provider_timeout_or_private_error_is_not_retried_or_copied(self):
        reader = SyntheticReader()
        def broken(*_): raise RuntimeError('SYNTHETIC_PRIVATE_PROVIDER_BODY')
        reader.__class__ = type('BrokenReader', (SyntheticReader,), {'__call__': broken})
        with self.assertRaisesRegex(ValueError, 'CAPTURE_INCOMPLETE'): self.run_collect(create=True, reader=reader)
        data = (self.path/'journal.sqlite').read_bytes()
        self.assertNotIn(b'SYNTHETIC_PRIVATE_PROVIDER_BODY', data)
        with self.open() as journal:
            self.assertEqual(journal.rows[-1]['kind'], 'INTENT')
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_ATTEMPT'): self.run_collect()

    def test_wrong_identity_preserves_attempt_and_stops_before_logs(self):
        reader = SyntheticReader()
        good = reader.identity
        def wrong():
            result = good(); result['UserId'] = 'WRONG:mock-session'; return result
        reader.identity = wrong
        with self.assertRaisesRegex(ValueError, 'IDENTITY_NOT_CONFIRMED'): self.run_collect(create=True, reader=reader)
        self.assertEqual(reader.calls, [])
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_ATTEMPT'): self.run_collect()

    def test_resume_rechecks_new_session_identity(self):
        count = 0
        def stop(point):
            nonlocal count
            if point == 'after_page':
                count += 1
                if count == 1: raise Interruption()
        with self.assertRaises(Interruption): self.run_collect(create=True, fault=stop)
        reader = SyntheticReader()
        reader.identity = lambda: dict(Account='000000000000')
        with self.assertRaisesRegex(ValueError, 'IDENTITY_NOT_CONFIRMED'): self.run_collect(reader=reader)
        self.assertEqual(reader.calls, [])

    def test_expired_window_or_resume_age_prevents_even_sts(self):
        with self.assertRaises(Interruption):
            self.run_collect(create=True, fault=lambda p: (_ for _ in ()).throw(Interruption()) if p == 'after_page' else None)
        for time in ('2026-11-13T04:00:00Z', '2026-11-13T03:31:00Z', '2026-11-13T02:58:00Z'):
            reader = SyntheticReader()
            with self.assertRaises(ValueError): self.run_collect(reader=reader, clock=lambda:time)
            self.assertEqual((reader.identities, reader.calls), (0, []))

    def test_mutated_scope_collection_approval_or_role_cannot_reuse_store(self):
        self.run_collect(create=True)
        for field, value in [('collection_id','other'), ('collector_role_id','AROA'+'B'*17), ('read_approval_reference','NEW')]:
            updated = dict(self.req, **{field:value}); raw = core.encode(updated)
            binding = core.digest(SCOPE+b'\0'+raw)
            with self.subTest(field=field), self.assertRaises(ValueError):
                with Journal(self.path, binding, FakeProtection()): pass

    def test_malformed_page_is_preserved_but_never_resumed(self):
        reader = SyntheticReader()
        reader.__class__ = type('MalformedReader', (SyntheticReader,), {'__call__':lambda *_: b'{invalid'})
        with self.assertRaisesRegex(ValueError, 'CAPTURE_INCOMPLETE'): self.run_collect(create=True, reader=reader)
        with self.open() as journal:
            self.assertEqual(journal.rows[-1]['kind'], 'PAGE')
        reader = SyntheticReader()
        with self.assertRaisesRegex(ValueError, 'CACHED_CAPTURE_INVALID'): self.run_collect(reader=reader)
        self.assertEqual(reader.identities, 0)

    def test_transaction_failure_before_page_commit_leaves_unknown_intent(self):
        def fault(point, kind):
            if point == 'before_commit' and kind == 'PAGE': raise OSError('SYNTHETIC_DISK_FULL')
        with self.open(True, fault) as journal:
            with self.assertRaisesRegex(ValueError, 'CAPTURE_INCOMPLETE'):
                collector.collect(SCOPE, self.raw, journal, SyntheticReader(), clock=lambda:TIME)
        with self.open() as journal: self.assertEqual(journal.rows[-1]['kind'], 'INTENT')
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_ATTEMPT'): self.run_collect()

    def test_failure_before_log_intent_commit_prevents_log_call(self):
        reader=SyntheticReader()
        def fault(point,kind):
            if point=='before_commit' and kind=='INTENT': raise OSError('SYNTHETIC_DISK_FULL')
        with self.open(True,fault) as journal:
            with self.assertRaises(ValueError): collector.collect(SCOPE,self.raw,journal,reader,clock=lambda:TIME)
        self.assertEqual(reader.calls,[])

    def test_resume_after_final_commit_never_reissues_sdk_calls(self):
        def fault(point,kind):
            if point=='after_commit' and kind=='FINAL': raise Interruption()
        with self.assertRaises(Interruption),self.open(True,fault) as journal:
            collector.collect(SCOPE,self.raw,journal,SyntheticReader(),clock=lambda:TIME)
        reader=SyntheticReader();self.run_collect(reader=reader)
        self.assertEqual((reader.identities,reader.calls),(0,[]))

    def test_page_commit_then_interrupt_is_recoverable(self):
        def fault(point, kind):
            if point == 'after_commit' and kind == 'PAGE': raise Interruption()
        with self.assertRaises(Interruption), self.open(True, fault) as journal:
            collector.collect(SCOPE, self.raw, journal, SyntheticReader(), clock=lambda:TIME)
        reader = SyntheticReader(); self.run_collect(reader=reader)
        self.assertEqual(len(reader.calls), 4)

    def test_budget_is_not_reset_by_restart(self):
        with self.assertRaises(Interruption):
            self.run_collect(create=True, fault=lambda p: (_ for _ in ()).throw(Interruption()) if p == 'after_page' else None)
        reader = SyntheticReader()
        with patch.object(core, 'MAX_CALLS', 1), self.assertRaises(ValueError): self.run_collect(reader=reader)
        self.assertEqual(reader.calls, [])

    def test_cross_page_backwards_clock_never_seals_final_and_reopen_does_not_call(self):
        ticks=0
        def clock():
            nonlocal ticks
            ticks+=1
            return '2026-11-13T02:59:59Z' if 9 <= ticks <= 11 else TIME
        with self.assertRaises(ValueError): self.run_collect(create=True,clock=clock)
        with self.open() as journal: self.assertNotIn('FINAL',[r['kind'] for r in journal.rows])
        reader=SyntheticReader()
        with self.assertRaises(ValueError): self.run_collect(reader=reader)
        self.assertEqual((reader.identities,reader.calls),(0,[]))

    def test_false_execution_gate_or_missing_references_rejected_before_store(self):
        for field, val in [('execute_aws_read',True),('execute_upload',True),('execution_gate','GO'),('collector_role_id',None),
                           ('read_approval_reference',''),('max_resume_age_seconds',True),('scope_sha256','0'*64)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                collector.validate_request(SCOPE, core.encode(dict(self.req, **{field:val})), live=False)

    def test_live_entry_rejects_preparation_input_before_windows_or_sdk(self):
        with patch.object(collector, 'WindowsProtection', side_effect=AssertionError('NO_LOCAL_OR_NETWORK_IO')):
            with self.assertRaises(ValueError): collector.collect_live(SCOPE, self.raw, self.path, {})

    def test_subprocess_death_releases_lock_and_replays_committed_page(self):
        self._kill('after_page')
        reader = SyntheticReader(); self.run_collect(reader=reader)
        self.assertEqual(len(reader.calls), 4)

    def test_subprocess_death_with_intent_holds_without_calls(self):
        self._kill('after_intent')
        reader = SyntheticReader()
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_ATTEMPT'): self.run_collect(reader=reader)
        self.assertEqual((reader.identities,reader.calls),(0,[]))

    def _kill(self, point):
        code = '''import sys,os
sys.path.insert(0,sys.argv[1]);sys.path.insert(0,sys.argv[2])
from test_dr_cloudwatch_collector import *
raw=core.encode(request());binding=core.digest(SCOPE+b'\\0'+raw)
with Journal(sys.argv[3],binding,FakeProtection(),create=True) as journal:
    collector.collect(SCOPE,raw,journal,SyntheticReader(),clock=lambda:TIME,fault=lambda p:os._exit(91) if p==sys.argv[4] else None)
'''
        env = {k:v for k,v in os.environ.items() if not k.startswith('AWS_')}
        result = subprocess.run([sys.executable,'-c',code,str(ROOT/'scripts'),str(ROOT/'scripts/tests'),str(self.path),point],
                                env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        self.assertEqual(result.returncode,91,result.stderr.decode())


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'store';self.binding='a'*64
    def open(self,create=False):return Journal(self.path,self.binding,FakeProtection(),create=create)

    def test_two_writers_cannot_acquire_same_journal(self):
        with self.open(True) as journal:
            journal.append('HEADER',dict(test='SYNTHETIC'))
            with self.assertRaisesRegex(ValueError,'JOURNAL_BUSY'): self.open()

    def test_tail_removal_detected_by_encrypted_head(self):
        with self.open(True) as journal:
            journal.append('HEADER',{});journal.append('TEST',{})
        with closing(sqlite3.connect(self.path/'journal.sqlite')) as db:
            with db: db.execute('DELETE FROM records WHERE seq=1')
        with self.assertRaisesRegex(ValueError,'JOURNAL_HEAD'): self.open()

    def test_cipher_tamper_and_wrong_context_rejected(self):
        with self.open(True) as journal: journal.append('HEADER',{})
        with self.assertRaises(ValueError): Journal(self.path,'b'*64,FakeProtection())
        with closing(sqlite3.connect(self.path/'journal.sqlite')) as db:
            with db: db.execute("UPDATE records SET cipher=x'0001' WHERE seq=0")
        with self.assertRaises(ValueError): self.open()

    def test_preexisting_create_unexpected_file_and_missing_store_rejected(self):
        self.path.mkdir()
        with self.assertRaises(FileExistsError): self.open(True)
        (self.path/'unapproved.txt').write_text('SYNTHETIC')
        with self.assertRaises(ValueError): self.open()

    def test_database_hardlink_is_rejected(self):
        with self.open(True): pass
        os.link(self.path/'journal.sqlite',Path(self.tmp.name)/'duplicate')
        with self.assertRaisesRegex(ValueError,'JOURNAL_FILE_INVALID'): self.open()

    def test_local_unc_and_reparse_paths_are_rejected_before_open(self):
        with self.assertRaises(ValueError): Journal('//server/test/store',self.binding,FakeProtection(),create=True)

    def test_seal_failure_before_commit_leaves_previous_record(self):
        with self.open(True) as journal:
            journal.append('HEADER',{})
            with patch.object(journal.protection,'seal',side_effect=OSError('SYNTHETIC')):
                with self.assertRaises(OSError): journal.append('TEST',{})
        with self.open() as journal: self.assertEqual(len(journal.rows),1)

    def test_close_failure_still_releases_os_lock(self):
        journal=self.open(True);actual=journal.db
        journal.db=SimpleNamespace(close=lambda:(_ for _ in ()).throw(OSError('SYNTHETIC_CLOSE')))
        try:
            with self.assertRaises(OSError):journal.close()
            self.assertIsNone(journal.lock)
        finally:
            actual.close()
            if journal.lock is not None:journal.lock.close()

    def test_rollback_sidecar_hardlink_is_rejected_before_sqlite_recovery(self):
        with self.open(True):pass
        side=self.path/'journal.sqlite-journal';side.write_bytes(b'SYNTHETIC')
        os.link(side,Path(self.tmp.name)/'side-link')
        with self.assertRaisesRegex(ValueError,'JOURNAL_FILE_INVALID'):self.open()

    @unittest.skipUnless(os.name=='nt','Windows DPAPI/DACL local-OS test; synthetic data only')
    def test_windows_dpapi_dacl_and_journal_roundtrip(self):
        protection=WindowsProtection();context=b'SYNTHETIC_CONTEXT';plaintext=b'SYNTHETIC_PRIVATE_LOG'
        cipher=protection.seal(plaintext,context)
        self.assertNotIn(plaintext,cipher)
        self.assertEqual(protection.open(cipher,context),plaintext)
        with self.assertRaises(ValueError): protection.open(cipher,b'WRONG_CONTEXT')
        with Journal(self.path,self.binding,protection,create=True) as journal: journal.append('HEADER',dict(log=plaintext.decode()))
        self.assertNotIn(plaintext,(self.path/'journal.sqlite').read_bytes())
        with Journal(self.path,self.binding,protection) as journal:
            self.assertEqual(journal.rows[0]['value']['log'],plaintext.decode())

    @unittest.skipUnless(os.name=='nt','Windows native child-DACL rejection; synthetic data only')
    def test_windows_permissive_child_dacl_blocks_reopen(self):
        import ctypes
        from ctypes import wintypes
        protection=WindowsProtection()
        with Journal(self.path,self.binding,protection,create=True): pass
        sd=ctypes.c_void_p()
        convert=protection.advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.c_void_p]
        self.assertTrue(convert('D:P(A;;FA;;;WD)',1,ctypes.byref(sd),None))
        try:
            protection.advapi.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p]
            self.assertTrue(protection.advapi.SetFileSecurityW(str(self.path/'journal.sqlite'),0x80000004,sd))
        finally: protection.kernel.LocalFree(sd)
        try:
            with self.assertRaisesRegex(ValueError,'PRIVATE_DACL_REQUIRED'):
                Journal(self.path,self.binding,protection)
        finally:
            protection.file(self.path/'journal.sqlite',create=True)

    @unittest.skipUnless(os.name=='nt','Windows native ACL control-flag compatibility; synthetic data only')
    def test_windows_protected_auto_inherited_acl_accepts_only_exact_user(self):
        import ctypes
        from ctypes import wintypes
        protection=WindowsProtection()
        with Journal(self.path,self.binding,protection,create=True): pass
        def set_acl(path,sddl):
            sd=ctypes.c_void_p()
            convert=protection.advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
            convert.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.c_void_p]
            self.assertTrue(convert(sddl,1,ctypes.byref(sd),None))
            try:
                self.assertTrue(protection.advapi.SetFileSecurityW(str(path),0x80000004,sd))
            finally: protection.kernel.LocalFree(sd)
        sid=protection._sid()
        set_acl(self.path,'D:PAI(A;OICI;FA;;;'+sid+')')
        set_acl(self.path/'journal.sqlite','D:PAI(A;;FA;;;'+sid+')')
        with Journal(self.path,self.binding,protection): pass
        try:
            for sddl in ['D:PAI(A;;FA;;;'+sid+')(A;;FR;;;WD)', 'D:PAI(A;;FR;;;'+sid+')']:
                set_acl(self.path/'journal.sqlite',sddl)
                with self.assertRaisesRegex(ValueError,'PRIVATE_DACL_REQUIRED'):
                    Journal(self.path,self.binding,protection)
        finally: protection.file(self.path/'journal.sqlite',create=True)

        # Parse real Windows descriptors without SetFileSecurity's protected flag:
        # missing protection, extra/deny trustees, bad masks and inheritance fail.
        convert=protection.advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
        for directory,sddl,expected in [(True,'D:PAI(A;OICI;FA;;;'+sid+')',sid),
                (False,'D:PAI(A;;FA;;;'+sid+')',sid), (False,'D:AI(A;ID;FA;;;'+sid+')',sid),
                (True,'D:PAI(A;OICI;FA;;;SY)','S-1-5-18')]:
            sd=ctypes.c_void_p()
            self.assertTrue(convert(sddl,1,ctypes.byref(sd),None))
            try: protection._verify_acl(sd,expected,directory=directory)
            finally: protection.kernel.LocalFree(sd)
        for directory,sddl in [(True,'D:AI(A;OICI;FA;;;'+sid+')'),
                (True,'D:P(A;;FA;;;'+sid+')'), (True,'D:P(A;OICIID;FA;;;'+sid+')'),
                (False,'D:(A;;FA;;;'+sid+')'), (False,'D:P(D;;FA;;;'+sid+')'),
                (False,'D:P(A;OI;FA;;;'+sid+')'), (False,'D:P(A;;FA;;;WD)'),
                (False,'D:P(A;;FR;;;'+sid+')'), (False,'D:P')]:
            sd=ctypes.c_void_p()
            self.assertTrue(convert(sddl,1,ctypes.byref(sd),None))
            try:
                with self.assertRaisesRegex(ValueError,'PRIVATE_DACL_REQUIRED'):
                    protection._verify_acl(sd,sid,directory=directory)
            finally: protection.kernel.LocalFree(sd)


class SDKTests(unittest.TestCase):
    def setUp(self):
        self.raw=core.encode(request(True))
        self.credentials=dict(access_key_id='SYNTHETIC_ACCESS',secret_access_key='SYNTHETIC_SECRET',session_token='SYNTHETIC_TOKEN')

    def test_factory_makes_no_api_calls_and_ignores_ambient_configuration(self):
        with patch.dict(os.environ,{'AWS_PROFILE':'MISSING_SYNTHETIC_PROFILE','AWS_ENDPOINT_URL':'https://invalid.example',
                'HTTPS_PROXY':'https://invalid.example','AWS_CA_BUNDLE':'MISSING_SYNTHETIC_CA'}):
            reader=collector.build_reader(SCOPE,self.raw,self.credentials)
        self.addCleanup(reader.close)
        for service,client in [('sts',reader.sts),('logs',reader.logs)]:
            self.assertEqual(client.meta.endpoint_url,f'https://{service}.ap-northeast-3.amazonaws.com')
            self.assertEqual(client.meta.config.retries['total_max_attempts'],1)
            self.assertEqual(client.meta.config.proxies,{})
            self.assertIs(client._endpoint.http_session._verify,True)

    def test_stubber_sts_and_logs_dispatch_without_network(self):
        from botocore.stub import Stubber
        reader=collector.build_reader(SCOPE,self.raw,self.credentials);self.addCleanup(reader.close)
        with Stubber(reader.sts) as sts,Stubber(reader.logs) as logs:
            identity=SyntheticReader().identity();sts.add_response('get_caller_identity',identity,{})
            params=dict(logGroupName=core.GROUP,orderBy='LogStreamName',descending=False,limit=50)
            logs.add_response('describe_log_streams',dict(logStreams=[],ResponseMetadata=dict(HTTPStatusCode=200,RequestId='synthetic')),params)
            self.assertEqual(collector.check_identity(reader.identity(),request())['account'],'299311846289')
            self.assertEqual(json.loads(reader('DescribeLogStreams',params))['logStreams'],[])
            sts.assert_no_pending_responses();logs.assert_no_pending_responses()

    def test_wire_rejects_wrong_host_get_query_and_mutating_target(self):
        good=dict(url='https://logs.ap-northeast-3.amazonaws.com/',method='POST',headers={'X-Amz-Target':b'Logs_20140328.GetLogEvents'})
        collector.wire_guard('logs',SimpleNamespace(**good))
        for mutate in [dict(url='http://logs.ap-northeast-3.amazonaws.com/'),dict(url='https://logs.ap-northeast-2.amazonaws.com/'),
                       dict(method='GET'),dict(url='https://logs.ap-northeast-3.amazonaws.com/?secret=x'),
                       dict(headers={'X-Amz-Target':'Logs_20140328.DeleteLogGroup'})]:
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):collector.wire_guard('logs',SimpleNamespace(**dict(good,**mutate)))

    def test_no_default_credentials_and_no_mutation_dispatch(self):
        with patch('botocore.session.Session',side_effect=AssertionError('NO_CHAIN')):
            with self.assertRaises(ValueError):collector.build_reader(SCOPE,self.raw,{})
        reader=collector.build_reader(SCOPE,self.raw,self.credentials);self.addCleanup(reader.close)
        with self.assertRaises(ValueError):reader('DeleteLogGroup',dict(logGroupName=core.GROUP))

    def test_even_direct_sdk_reader_requires_verified_identity(self):
        reader=collector.build_reader(SCOPE,self.raw,self.credentials);self.addCleanup(reader.close)
        with patch.object(reader.logs,'describe_log_streams',side_effect=AssertionError('NO_LOG_CALL')):
            with self.assertRaisesRegex(ValueError,'IDENTITY_GATE_CLOSED'):
                reader('DescribeLogStreams',dict(logGroupName=core.GROUP,orderBy='LogStreamName',descending=False,limit=50))

    def test_direct_sdk_provider_exception_does_not_expose_private_message(self):
        reader=collector.build_reader(SCOPE,self.raw,self.credentials);self.addCleanup(reader.close)
        reader.identity_ok=True
        with patch.object(reader.logs,'describe_log_streams',side_effect=RuntimeError('SYNTHETIC_PRIVATE_PROVIDER_BODY')):
            with self.assertRaises(ValueError) as raised:
                reader('DescribeLogStreams',dict(logGroupName=core.GROUP,orderBy='LogStreamName',descending=False,limit=50))
        self.assertNotIn('PRIVATE_PROVIDER',str(raised.exception))

    def test_low_level_reader_cannot_widen_window_fields_or_page_limits(self):
        reader=collector.build_reader(SCOPE,self.raw,self.credentials);self.addCleanup(reader.close)
        start,end=core.validate_plan(json.loads(SCOPE))
        get=dict(logGroupName=core.GROUP,logStreamName='synthetic',startTime=start,endTime=end,startFromHead=True,unmask=False,limit=1000)
        describe=dict(logGroupName=core.GROUP,orderBy='LogStreamName',descending=False,limit=50)
        with patch.object(reader.logs,'get_log_events',side_effect=AssertionError('NO_DISPATCH')), \
                patch.object(reader.logs,'describe_log_streams',side_effect=AssertionError('NO_DISPATCH')):
            for mutate in [dict(startTime=0),dict(endTime=end+1),dict(limit=10000),dict(unmask=True),dict(logStreamName='bad:*'),dict(extra='x'),dict(nextToken='')]:
                with self.subTest(mutate=mutate),self.assertRaises(ValueError):reader('GetLogEvents',dict(get,**mutate))
            for mutate in [dict(logStreamNamePrefix='date'),dict(descending=True),dict(orderBy='LastEventTime'),dict(limit=1000)]:
                with self.subTest(mutate=mutate),self.assertRaises(ValueError):reader('DescribeLogStreams',dict(describe,**mutate))

    def test_full_sdk_stubber_collection_persists_derived_json_and_keeps_hold(self):
        from botocore.stub import Stubber
        req=request(True);raw=core.encode(req);binding=core.digest(SCOPE+b'\0'+raw)
        reader=collector.build_reader(SCOPE,raw,self.credentials);self.addCleanup(reader.close)
        with tempfile.TemporaryDirectory() as folder,Stubber(reader.sts) as sts,Stubber(reader.logs) as logs:
            sts.add_response('get_caller_identity',SyntheticReader(req).identity(),{})
            logs.add_response('describe_log_streams',dict(logStreams=[],ResponseMetadata=dict(HTTPStatusCode=200,RequestId='synthetic')),
                dict(logGroupName=core.GROUP,orderBy='LogStreamName',descending=False,limit=50))
            with Journal(Path(folder)/'store',binding,FakeProtection(),create=True) as journal:
                result=collector.collect(SCOPE,raw,journal,reader,live=True,clock=lambda:TIME)
                self.assertEqual(result['receipt']['representation'],'SDK_PARSED_RESPONSE_CANONICAL_JSON_NOT_HTTP_WIRE')
                self.assertEqual(result['receipt']['execution_gate'],'HOLD')
                self.assertFalse(result['receipt']['remote_archive_verified'])
            sts.assert_no_pending_responses();logs.assert_no_pending_responses()


if __name__=='__main__':unittest.main()
