"""Archived inputs -> imported verdict -> Evidence -> HOLD; never live probes."""
import copy
from datetime import timedelta
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'aws/lambda')]
import dr_delivery_inputs as prepare
import test_dr_delivery_inputs as input_fixture
import test_target_identity as identity
import test_dr_precheck_executor as asl
from dr_precheck import contract as c, workflow as w, delivery_adapter as a, handlers as h
from dr_precheck.storage import FileStore, S3Store

NOW = identity.NOW


class DeliveryAdapterTests(unittest.TestCase):
    def setUp(self):
        self.fixture = input_fixture.DeliveryInputTests()
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.request = {**copy.deepcopy(self.fixture.request), 'mode':'READ_ONLY', 'max_age_seconds':300}
        self.snapshot = prepare.prepare(self.fixture.repo, self.fixture.request, reader=self.reader, clock=lambda:NOW)
        self.request['delivery_plan'] = copy.deepcopy(self.snapshot['delivery_plan'])

    def reader(self, resource, namespace, name):
        obj = self.fixture.reader(resource, namespace, name)
        if resource == 'deployment':
            obj['status']={'observedGeneration':2,'readyReplicas':0}
            obj['spec']['template']['spec'].update(imagePullSecrets=[{'name':'ghcr-secret'}],
                volumes=[{'csi':{'volumeAttributes':{'secretProviderClass':'db-provider'}}}])
        return obj

    def begin(self, snapshot=None):
        raw = c.encoded(snapshot or self.snapshot)
        key = self.request['run_id']+'/inputs/delivery.json'
        self.store.put_once(key,raw)
        self.request['delivery_input']={'ref':self.store.uri(key),'sha256':c.digest(raw)}
        self.handle=w.begin(self.request,'delivery-execution',self.store,now=NOW)['run']
        self.manifest=w.manifest_for(self.handle,self.store)
        return self.handle

    def check(self): return w.check_and_record(self.handle,'DELIVERY_CONFIG',self.store,now=NOW)

    def report(self, now=NOW):return w.finalize(self.handle,self.store,now=now)['report']

    def test_prepared_zero_replicas_passes_but_final_gate_holds(self):
        self.begin(); claim=self.check()
        self.assertEqual(claim['status'],'PASS')
        self.assertEqual(claim['target'],self.request['target'])
        raw=self.store.get(self.request['run_id']+'/evidence/DELIVERY_CONFIG.json')
        self.assertEqual(c.digest(raw),claim['evidence']['sha256'])
        self.assertEqual(a.review_bytes(raw,self.manifest,now=NOW,store=self.store)['status'],'PASS')
        self.assertEqual(self.report()['execution_gate'],'HOLD')
        self.assertFalse(self.report()['recovery_authorized'])

    def test_missing_plan_and_input_never_uses_synthetic_delivery_pass(self):
        self.request.pop('delivery_plan')
        handle=w.begin(self.request,'unconfigured',self.store,now=NOW)['run']
        claim=w.check_and_record(handle,'DELIVERY_CONFIG',self.store,now=NOW)
        self.assertEqual(claim['status'],'NOT_VERIFIED')
        self.assertEqual(claim['reason_code'],'DELIVERY_PLAN_AND_INPUT_REQUIRED')

    def test_no_live_reads_cannot_be_a_prepared_pass(self):
        snapshot=prepare.prepare(self.fixture.repo,self.fixture.request,clock=lambda:NOW)
        self.begin(snapshot); self.assertEqual(self.check()['status'],'NOT_VERIFIED')

    def test_plan_resource_or_input_ref_rebinding_is_rejected_before_manifest(self):
        self.begin()
        for mutate in ('plan','ref','hash','missing'):
            req=copy.deepcopy(self.request); req['run_id']='invalid-'+mutate
            req['delivery_input']['ref']=self.store.uri(req['run_id']+'/inputs/delivery.json')
            if mutate=='plan':req['delivery_plan']['gitops_revision']='f'*40
            elif mutate=='ref':req['delivery_input']['ref']='s3://foreign/other-run/input.json'
            elif mutate=='hash':req['delivery_input']['sha256']='not-sha'
            else:req.pop('delivery_input')
            with self.assertRaises(ValueError):w.begin(req,'invalid',self.store,now=NOW)
            self.assertIsNone(self.store.get(req['run_id']+'/manifest.json'))

    def test_same_run_plan_or_hash_changes_conflict(self):
        self.begin();req=copy.deepcopy(self.request)
        req['delivery_input']['sha256']='f'*64
        with self.assertRaises(Exception):w.begin(req,'delivery-execution',self.store,now=NOW)

    def test_snapshot_run_target_plan_or_context_mismatch_is_not_verified(self):
        self.begin()
        for key,value in (('run_id','other-run'),('target',{}),('plan_ref','other-plan'),('requested_context','other-context')):
            snapshot=copy.deepcopy(self.snapshot);snapshot[key]=value
            with self.assertRaises(ValueError):a.normalize(snapshot,self.manifest)

    def test_schema_or_git_file_set_is_required(self):
        self.begin()
        for mutate in ('schema','git'):
            snapshot=copy.deepcopy(self.snapshot)
            if mutate=='schema':snapshot['schema_version']='old-schema'
            else:snapshot['git_source_sha256'].pop(next(iter(snapshot['git_source_sha256'])))
            with self.assertRaises(ValueError):a.normalize(snapshot,self.manifest)

    def test_query_set_order_identity_and_selector_are_bound(self):
        self.begin()
        for mutate in ('duplicate','namespace','selector','missing'):
            snapshot=copy.deepcopy(self.snapshot)
            if mutate=='duplicate':snapshot['queries'][1]=snapshot['queries'][0]
            elif mutate=='namespace':snapshot['queries'][0]['namespace']='foreign'
            elif mutate=='selector':snapshot['queries'][2]['name_or_selector']='app=other'
            else:snapshot['queries'].pop()
            with self.assertRaises(ValueError):a.normalize(snapshot,self.manifest)

    def test_source_or_repository_mismatch_is_fail_even_with_same_tag(self):
        self.begin()
        for key,value in (('source_matches_pinned',False),('image_repository','ghcr.io/foreign/backend')):
            snapshot=copy.deepcopy(self.snapshot);snapshot['observations']['apps']['backend'][key]=value
            wrapper=a.load_input(self.manifest,self.store);wrapper['snapshot']=a.normalize(snapshot,self.manifest)
            self.assertEqual(a.verdict(wrapper,self.manifest,NOW)['status'],'FAIL')

    def test_confirmed_revision_mismatch_survives_other_query_failure(self):
        self.snapshot['observations']['apps']['backend']['revision']='f'*40
        self.snapshot['queries'][1]['query_state']='QUERY_FAILED'
        self.begin();self.assertEqual(self.check()['status'],'FAIL')

    def test_failed_query_does_not_reuse_stale_success_data(self):
        self.snapshot['queries'][0]['query_state']='QUERY_FAILED'
        self.begin();self.assertEqual(self.check()['status'],'NOT_VERIFIED')
        safe=a.load_input(self.manifest,self.store)['snapshot']['observations']['apps']['backend']
        self.assertNotIn('revision',safe)

    def test_stale_future_or_missing_query_times_are_not_verified(self):
        self.begin()
        for value in (None,c.stamp(NOW-timedelta(seconds=301)),c.stamp(NOW+timedelta(seconds=1))):
            snapshot=copy.deepcopy(self.snapshot);snapshot['queries'][0]['observed_at_utc']=value
            wrapper=a.load_input(self.manifest,self.store);wrapper['snapshot']=a.normalize(snapshot,self.manifest)
            self.assertEqual(a.verdict(wrapper,self.manifest,NOW)['status'],'NOT_VERIFIED')

    def test_finalize_expires_old_pass_and_retry_does_not_refresh_it(self):
        self.begin();self.check()
        self.assertEqual(w.check_and_record(self.handle,'DELIVERY_CONFIG',self.store,now=NOW+timedelta(seconds=301))['status'],'PASS')
        self.assertEqual(self.report(NOW+timedelta(seconds=301))['checks'][2]['status'],'NOT_VERIFIED')

    def test_input_hash_tampering_is_fail_and_deletion_is_not_verified(self):
        self.begin();self.check()
        path=Path(self.temp.name)/a.input_key(self.manifest);original=path.read_bytes()
        path.write_bytes(b'changed')
        self.assertEqual(self.report()['checks'][2]['status'],'FAIL')
        path.write_bytes(original);path.unlink()
        self.assertEqual(self.report()['checks'][2]['status'],'NOT_VERIFIED')

    def test_missing_input_records_negative_evidence_instead_of_task_success_pass(self):
        self.begin();(Path(self.temp.name)/a.input_key(self.manifest)).unlink()
        claim=self.check();self.assertEqual(claim['status'],'NOT_VERIFIED')
        self.assertIsNotNone(claim['evidence']['ref'])
        self.assertEqual(claim['reason_code'],'DELIVERY_INPUT_UNAVAILABLE')

    def test_input_changes_between_collection_and_review_preserve_new_hash_fail(self):
        self.begin();original=self.store.get;count=0
        def changing(key):
            nonlocal count
            if key==a.input_key(self.manifest):
                count+=1
                if count>1:return b'changed during review'
            return original(key)
        with patch.object(self.store,'get',side_effect=changing):claim=self.check()
        self.assertEqual(claim['status'],'FAIL')
        self.assertEqual(claim['reason_code'],'DELIVERY_INPUT_HASH_MISMATCH')
        self.assertEqual(self.report()['checks'][2]['status'],'FAIL')

    def test_input_disappears_between_collection_and_review_remains_not_verified(self):
        self.begin();original=self.store.get;count=0
        def disappearing(key):
            nonlocal count
            if key==a.input_key(self.manifest):
                count+=1
                if count>1:return None
            return original(key)
        with patch.object(self.store,'get',side_effect=disappearing):claim=self.check()
        self.assertEqual(claim['status'],'NOT_VERIFIED')

    def test_extras_env_and_secret_values_are_not_copied_into_evidence(self):
        self.snapshot['secret']='DO_NOT_CAPTURE'
        self.snapshot['observations']['apps']['backend']['env']='DO_NOT_CAPTURE'
        self.begin();claim=self.check()
        self.assertEqual(claim['status'],'PASS')
        raw=self.store.get(self.request['run_id']+'/evidence/DELIVERY_CONFIG.json')
        self.assertNotIn(b'DO_NOT_CAPTURE',raw)

    def test_active_bare_digest_or_mount_claims_do_not_prove_resource_ownership(self):
        self.request['target']['stage']='active';self.snapshot['target']['stage']='active'
        for plan in (self.request['delivery_plan'],self.snapshot['delivery_plan']):
            plan['stage']='active'
            for role in a.ROLES:plan['workloads'][role].update(replicas=1,image_digest='sha256:'+'a'*64)
        for role in a.ROLES:self.snapshot['observations']['apps'][role].update(
            spec_replicas=1,ready_replicas=1,running_image_digest='sha256:'+'a'*64,secret_mount_verified=True)
        self.begin();self.assertEqual(self.check()['status'],'NOT_VERIFIED')

    def test_false_pass_claim_is_rederived_from_input_and_evidence(self):
        self.snapshot['observations']['apps']['backend']['image_tag']='sha-fffffff'
        self.begin();self.assertEqual(self.check()['status'],'FAIL')
        path=Path(self.temp.name)/(self.request['run_id']+'/checks/DELIVERY_CONFIG.json')
        record=json.loads(path.read_bytes());record['claim']['status']='PASS';path.write_bytes(c.encoded(record))
        self.assertEqual(self.report()['checks'][2]['status'],'FAIL')

    def test_delivery_handler_runs_from_zip_in_isolated_process(self):
        self.begin()
        with tempfile.TemporaryDirectory(dir=ROOT/'.local') as folder:
            built=asl.packager.build(Path(folder)/'lambda.zip')
            script='''
import sys,json
sys.path.insert(0,sys.argv[1])
from datetime import datetime
from unittest.mock import patch
from dr_precheck import handlers as h,workflow as w
from dr_precheck.storage import FileStore
now=datetime.fromisoformat(sys.argv[4])
with patch.object(h,'configured_store',return_value=FileStore(sys.argv[2])),patch.object(w,'utcnow',return_value=now):
    event={'run':json.loads(sys.argv[3]),'check_id':'DELIVERY_CONFIG'}
    claim=h.check_handler(event,None)
    report=h.finalize_handler({'run':event['run']},None)['report']
assert claim['status']=='PASS'
assert report['execution_gate']=='HOLD' and report['recovery_authorized'] is False
print('DELIVERY_ZIP_HANDLER_PASS_HOLD')
'''
            result=subprocess.run([sys.executable,'-I','-c',script,built['archive'],self.temp.name,
                                   json.dumps(self.handle),NOW.isoformat()],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('DELIVERY_ZIP_HANDLER_PASS_HOLD',result.stdout)

    def test_real_handlers_asl_all_three_checks_pass_with_fake_aws_s3_and_still_hold(self):
        self.store=S3Store(asl.FakeS3(),'synthetic-dr-evidence','precheck')
        self.begin()
        self.request['replica_policy']={'max_lag_seconds':15,'max_observation_age_seconds':180}
        # ASL starts its own immutable RUN; reserve input under a fresh matching ID.
        req=copy.deepcopy(self.request);req['run_id']='delivery-asl'
        snapshot=copy.deepcopy(self.snapshot);snapshot['run_id']=req['run_id']
        raw=c.encoded(snapshot);key=req['run_id']+'/inputs/delivery.json';self.store.put_once(key,raw)
        req['delivery_input']={'ref':self.store.uri(key),'sha256':c.digest(raw)}
        responses=copy.deepcopy(identity.RESPONSES)
        responses['rds']['DBInstances'][0].update(Engine='postgres',DBInstanceStatus='available',ReadReplicaSourceDBInstanceIdentifier=req['target']['source_db_arn'])
        responses['cloudwatch']={'Label':'ReplicaLag','Datapoints':[{'Timestamp':NOW-timedelta(seconds=30),'Maximum':0,'Unit':'Seconds'}]}
        class Client:
            def __init__(self,service):self.service=service
            def __getattr__(self,operation):return lambda **kwargs:copy.deepcopy(responses[self.service])
            def close(self):pass
        from dr_precheck import identity_adapter as ia,target_identity as ti,replica_metadata as replica
        original=replica.collect_replica_metadata
        factory=lambda service,region:Client(service)
        with patch.object(h,'configured_store',return_value=self.store),patch.object(w,'utcnow',return_value=NOW), \
             patch.object(ia,'collect_target_identity',side_effect=lambda request,**kw:ti.collect_target_identity(request,client_factory=factory,clock=lambda:NOW)), \
             patch.object(replica,'collect_replica_metadata',side_effect=lambda request,**kw:original(request,client_factory=factory,clock=lambda:NOW)):
            state,data=asl.WorkflowDefinitionTests().execute_asl(req)
        self.assertEqual(state,'HumanReviewRequired')
        report=data['summary']['report']
        self.assertEqual([x['status'] for x in report['checks']],['PASS']*3)
        self.assertEqual(report['execution_gate'],'HOLD');self.assertFalse(report['recovery_authorized'])


if __name__=='__main__':unittest.main()
