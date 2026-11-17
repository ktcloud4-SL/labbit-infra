"""Trial identity, imported phase Evidence and Finalize: offline only."""
import copy
from datetime import timedelta
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'aws/lambda')]
import dr_delivery_phases as collector
import test_dr_delivery_phases as fixtures
import test_dr_precheck_executor as asl
import test_target_identity as identity
from dr_precheck import contract as c, workflow as w, phase_delivery as a, handlers as h
from dr_precheck.storage import FileStore, S3Store, ConflictError

NOW = identity.NOW


class TrialPhaseTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.PhaseTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = FileStore(self.temp.name)
        self.trial = {'trial_id': 'trial04', 'phase': 'pre-activation',
                      'run_ids': {p: 'trial04-' + p for p in a.PHASES},
                      'activation_replicas': {'backend': 1, 'web': 1}}

    def prepare(self, phase='pre-activation', mutate=None, reader=None):
        trial = {**copy.deepcopy(self.trial), 'phase': phase}
        req = copy.deepcopy(self.fixture.request)
        req.update(run_id=trial['run_ids'][phase], trial=trial)
        req['target']['stage'] = a.PHASES[phase]
        self.fixture.request = copy.deepcopy(req)
        active = phase == 'post-activation'
        snapshot = collector.collect(self.fixture.repo, req, phase,
            reader=reader or (self.fixture.active_override_reader if active else self.fixture.reader),
            activation_replicas=trial['activation_replicas'] if active else None,
            activation_profile='pinned-replica-override' if active else 'git-source', clock=lambda: NOW)
        if mutate: mutate(snapshot)
        key = req['run_id'] + '/inputs/delivery.json'
        raw = c.encoded(snapshot)
        self.store.put_once(key, raw)
        req.update(mode='READ_ONLY', max_age_seconds=300,
                   delivery_input={'ref': self.store.uri(key), 'sha256': c.digest(raw)})
        return req, snapshot

    def start(self, phase='pre-activation', mutate=None, reader=None):
        self.request, self.snapshot = self.prepare(phase, mutate, reader)
        self.handle = w.begin(self.request, 'execution-' + phase, self.store, now=NOW)['run']
        self.manifest = w.manifest_for(self.handle, self.store)
        return self.handle

    def check(self):
        return w.check_and_record(self.handle, 'DELIVERY_CONFIG', self.store, now=NOW)

    def final(self, now=NOW):
        return w.finalize(self.handle, self.store, now=now)['report']

    def assert_hold(self, report):
        self.assertEqual(report['execution_gate'], 'HOLD')
        self.assertEqual(report['precheck_status'], 'HOLD')
        self.assertFalse(report['recovery_authorized'])
        self.assertFalse(report['cloud_verified'])
        self.assertEqual({x['check_id']: x['status'] for x in
                         report['phase_evidence']['required_unverified_checks']},
                         {name: 'NOT_VERIFIED' for name in a.UNVERIFIED})

    def test_three_phase_runs_share_one_immutable_trial_and_each_finalize_holds(self):
        refs = set()
        for phase in a.PHASES:
            with self.subTest(phase=phase):
                self.start(phase)
                self.assertEqual(sum(x['status'] == 'PASS' for x in self.snapshot['checks']), 10)
                self.assertEqual(self.check()['status'], 'NOT_VERIFIED')
                report = self.final()
                self.assert_hold(report)
                phase_evidence = report['phase_evidence']
                self.assertEqual(phase_evidence['trial']['phase'], phase)
                self.assertEqual(phase_evidence['trial']['trial_id'], 'trial04')
                self.assertEqual(phase_evidence['observed_at_utc'], c.stamp(NOW))
                self.assertEqual(phase_evidence['input_evidence'], self.request['delivery_input'])
                refs.add(phase_evidence['input_evidence']['ref'])
        self.assertEqual(len(refs), 3)
        anchor = json.loads(self.store.get(a.anchor_key(self.trial)))
        self.assertNotIn('stage', anchor['target_identity'])
        self.assertEqual(anchor['run_ids'], self.trial['run_ids'])

    def test_same_execution_retry_is_idempotent_but_input_hash_change_is_rejected(self):
        self.start()
        self.assertEqual(w.begin(self.request, 'execution-pre-activation', self.store, now=NOW)['run'], self.handle)
        self.request['delivery_input']['sha256'] = 'f' * 64
        with self.assertRaises(ConflictError): w.begin(self.request, 'execution-pre-activation', self.store, now=NOW)

    def test_partial_begin_leaves_fixed_anchor_and_same_plan_can_resume(self):
        req, _ = self.prepare()
        original = self.store.put_once
        def interrupted(key, raw):
            if key == req['run_id'] + '/manifest.json': raise RuntimeError('interrupted')
            return original(key, raw)
        with patch.object(self.store, 'put_once', side_effect=interrupted), self.assertRaises(RuntimeError):
            w.begin(req, 'execution-pre-activation', self.store, now=NOW)
        self.assertIsNotNone(self.store.get(a.anchor_key(req['trial'])))
        self.assertIsNone(self.store.get(req['run_id'] + '/manifest.json'))
        self.assertEqual(w.begin(req, 'execution-pre-activation', self.store, now=NOW)['run']['run_id'], req['run_id'])

    def test_competing_anchor_winner_is_reread_and_conflicting_plan_is_rejected(self):
        req, _ = self.prepare()
        original = self.store.put_once
        def competing(key, raw):
            if key == a.anchor_key(req['trial']):
                winner = a.anchor_value(req); winner['plan_ref'] = 'other-plan'
                original(key, c.encoded(winner))
                raise ConflictError('winner')
            return original(key, raw)
        with patch.object(self.store, 'put_once', side_effect=competing), self.assertRaises(ConflictError):
            w.begin(req, 'execution-pre-activation', self.store, now=NOW)
        self.assertIsNone(self.store.get(req['run_id'] + '/manifest.json'))

    def test_same_prepared_stage_cannot_reuse_pre_run_id_for_cleanup(self):
        self.start()
        altered = copy.deepcopy(self.request)
        altered['trial']['phase'] = 'post-cleanup'
        with self.assertRaises(ValueError): w.begin(altered, 'cleanup-execution', self.store, now=NOW)
        self.assertEqual(w.manifest_for(self.handle, self.store)['trial']['phase'], 'pre-activation')

    def test_trial_rebinding_resource_plan_ttl_runs_or_replicas_conflicts(self):
        self.start()
        req, _ = self.prepare('post-activation')
        for field in ('target', 'plan_ref', 'max_age_seconds', 'run_ids', 'replicas'):
            altered = copy.deepcopy(req)
            if field == 'target': altered['target']['eks_cluster_name'] = 'different-cluster'
            elif field == 'plan_ref': altered['plan_ref'] = 'other-plan'
            elif field == 'max_age_seconds': altered[field] = 301
            elif field == 'run_ids': altered['trial']['run_ids']['post-cleanup'] = 'different-cleanup'
            else: altered['trial']['activation_replicas']['web'] = 2
            with self.subTest(field=field), self.assertRaises(ConflictError):
                w.begin(altered, 'execution-post-activation', self.store, now=NOW)
        self.assertIsNone(self.store.get(req['run_id'] + '/manifest.json'))

    def test_invalid_trial_rejected_before_any_store_write(self):
        req, _ = self.prepare()
        invalid = [None, {}, {**self.trial, 'phase': 'unknown'},
                   {**self.trial, 'trial_id': '../bad'}, {**self.trial, 'run_ids': {}},
                   {**self.trial, 'run_ids': {p: req['run_id'] for p in a.PHASES}},
                   {**self.trial, 'activation_replicas': {'backend': True, 'web': 1}}]
        for trial in invalid:
            altered = {**req, 'trial': trial}
            with self.subTest(trial=trial), self.assertRaises(ValueError):
                w.begin(altered, 'execution', self.store, now=NOW)
        self.assertIsNone(self.store.get(req['run_id'] + '/manifest.json'))

    def test_trial_requires_read_only_fixed_input_and_no_legacy_plan(self):
        req, _ = self.prepare()
        for change in ({'mode': 'SIMULATION'}, {'delivery_plan': {}}, {'delivery_input': None},
                       {'delivery_input': {'ref': 'foreign', 'sha256': 'a' * 64}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                w.begin({**req, **change}, 'invalid', self.store, now=NOW)

    def test_collector_rejects_phase_stage_profile_or_replica_plan_before_queries(self):
        req, _ = self.prepare()
        read = unittest.mock.Mock()
        with self.assertRaises(ValueError):
            collector.collect(self.fixture.repo, {k: req[k] for k in ('run_id','target','plan_ref','trial')},
                              'post-cleanup', reader=read)
        req, _ = self.prepare('post-activation')
        with self.assertRaises(ValueError):
            collector.collect(self.fixture.repo, {k: req[k] for k in ('run_id','target','plan_ref','trial')},
                              'post-activation', reader=read, activation_replicas={'backend': 1,'web': 1})
        read.assert_not_called()

    def test_report_mismatch_duplicate_checks_queries_or_promoted_safety_are_rejected(self):
        self.start()
        for field in ('trial', 'phase', 'run_id', 'target', 'plan_ref', 'requested_context', 'schema',
                      'checks', 'queries', 'git', 'safety', 'profile', 'gate'):
            snapshot = copy.deepcopy(self.snapshot)
            if field == 'trial': snapshot['trial']['trial_id'] = 'other'
            elif field == 'phase': snapshot['phase'] = 'post-cleanup'
            elif field == 'run_id': snapshot['run_id'] = 'other'
            elif field == 'target': snapshot['target']['stage'] = 'active'
            elif field == 'plan_ref': snapshot['plan_ref'] = 'other'
            elif field == 'requested_context': snapshot[field] = 'other'
            elif field == 'schema': snapshot['schema_version'] = 'labbit.dr.delivery-phase-report.v0.1-proposal'
            elif field == 'checks': snapshot['checks'][1] = snapshot['checks'][0]
            elif field == 'queries': snapshot['queries'][1] = snapshot['queries'][0]
            elif field == 'git': snapshot['git_source_sha256'] = {}
            elif field == 'safety': snapshot['checks'][-1]['status'] = 'PASS'
            elif field == 'profile': snapshot['activation_profile'] = 'pinned-replica-override'
            else: snapshot['execution_gate'] = 'GO'
            with self.subTest(field=field), self.assertRaises(ValueError): a.normalize(snapshot, self.manifest)

    def test_known_metadata_failure_survives_stale_or_failed_other_observation(self):
        def mutate(snapshot):
            snapshot['checks'][1].update(status='FAIL', reason_code='DECLARED_OR_LIVE_MISMATCH')
            snapshot['phase_status'] = 'FAIL'
            snapshot['queries'][0].update(query_state='QUERY_FAILED', observed_at_utc=None,
                                          reason_code='LIVE_READ_OR_RESPONSE_UNVERIFIED')
        self.start(mutate=mutate)
        self.assertEqual(self.check()['status'], 'FAIL')
        report = self.final(NOW + timedelta(seconds=301))
        self.assertEqual(report['checks'][2]['status'], 'FAIL')
        self.assert_hold(report)

    def test_missing_stale_future_or_unqueried_observation_never_passes(self):
        self.start()
        for at in (None, c.stamp(NOW-timedelta(seconds=301)), c.stamp(NOW+timedelta(seconds=1))):
            wrapper = a.load_input(self.manifest, self.store)
            wrapper['snapshot']['queries'][0]['observed_at_utc'] = at
            verdict = a.verdict(wrapper, self.manifest, NOW)
            self.assertEqual(verdict['status'], 'NOT_VERIFIED')
            self.assertEqual(verdict['reason_code'], 'PHASE_OBSERVATION_NOT_FRESH_OR_INCOMPLETE')
        self.check()
        self.assert_hold(self.final(NOW+timedelta(seconds=301)))

    def test_finalize_reloads_input_hash_and_missing_input_and_trial_anchor(self):
        self.start(); self.check()
        path = Path(self.temp.name) / a.input_key(self.manifest)
        raw = path.read_bytes()
        path.write_bytes(b'changed')
        self.assertEqual(self.final()['checks'][2]['status'], 'FAIL')
        path.write_bytes(raw); path.unlink()
        self.assertEqual(self.final()['phase_evidence']['input_state'], 'NOT_VERIFIED')
        path.write_bytes(raw)
        (Path(self.temp.name) / a.anchor_key(self.trial)).unlink()
        report = self.final()
        self.assertEqual(report['phase_evidence']['reason_code'], 'TRIAL_ANCHOR_UNAVAILABLE_OR_CHANGED')
        self.assert_hold(report)

    def test_old_or_false_pass_claim_cannot_upgrade_phase_or_authorize_recovery(self):
        self.start(); self.check()
        path = Path(self.temp.name) / (self.request['run_id'] + '/checks/DELIVERY_CONFIG.json')
        record = json.loads(path.read_bytes()); record['claim']['status'] = 'PASS'
        path.write_bytes(c.encoded(record))
        report = self.final()
        self.assertEqual(report['checks'][2]['status'], 'NOT_VERIFIED')
        self.assert_hold(report)

    def test_evidence_allowlist_does_not_import_extra_secret_or_raw_provider_fields(self):
        self.start(mutate=lambda s: s.update(secret='DO_NOT_CAPTURE', raw_provider={'token':'DO_NOT_CAPTURE'}))
        claim = self.check()
        raw = self.store.get(self.request['run_id'] + '/evidence/DELIVERY_CONFIG.json')
        self.assertNotIn(b'DO_NOT_CAPTURE', raw)
        self.assertEqual(claim['status'], 'NOT_VERIFIED')

    def test_invalid_timestamp_values_are_not_copied_to_derived_evidence_or_report(self):
        def mutate(snapshot):
            snapshot['queries'][0]['observed_at_utc'] = 'DO_NOT_CAPTURE_TIMESTAMP'
            snapshot['collected_at_utc'] = 'DO_NOT_CAPTURE_COLLECTED'
        self.start(mutate=mutate); self.check()
        raw = self.store.get(self.request['run_id'] + '/evidence/DELIVERY_CONFIG.json')
        self.assertNotIn(b'DO_NOT_CAPTURE', raw)
        self.assertNotIn('DO_NOT_CAPTURE', json.dumps(self.final()))
        self.assert_hold(self.final())

    def test_unknown_check_reason_is_rejected_without_copying_original_value(self):
        self.start(mutate=lambda s: s['checks'][0].update(reason_code='DO_NOT_CAPTURE_REASON'))
        self.assertEqual(self.check()['status'], 'NOT_VERIFIED')
        raw = self.store.get(self.request['run_id'] + '/evidence/DELIVERY_CONFIG.json')
        self.assertNotIn(b'DO_NOT_CAPTURE', raw)
        self.assertNotIn('DO_NOT_CAPTURE', json.dumps(self.final()))

    def test_handler_failure_report_preserves_trial_and_four_unverified(self):
        self.start()
        report = w.hold(self.handle, self.store, now=NOW)['report']
        self.assert_hold(report)
        self.assertEqual(report['phase_evidence']['trial'], self.trial)

    def test_fake_s3_and_real_handlers_asl_keep_trial_delivery_not_verified_and_hold(self):
        self.store = S3Store(asl.FakeS3(), 'synthetic-dr-evidence', 'precheck')
        req, _ = self.prepare()
        with patch.object(h, 'configured_store', return_value=self.store), patch.object(w, 'utcnow', return_value=NOW), \
             patch.object(w, 'check_and_record', wraps=w.check_and_record) as check:
            # Identity is deliberately unavailable; test must never contact AWS.
            from dr_precheck import identity_adapter
            with patch.object(identity_adapter, 'collect_target_identity', side_effect=PermissionError):
                state, data = asl.WorkflowDefinitionTests().execute_asl(req)
        self.assertEqual(state, 'Held')
        self.assertEqual(check.call_count, 3)
        self.assertEqual(data['summary']['report']['checks'][2]['status'], 'NOT_VERIFIED')
        self.assert_hold(data['summary']['report'])

    def test_packaged_lambda_imports_phase_adapter_and_finalizes_trial_offline(self):
        self.start()
        with tempfile.TemporaryDirectory(dir=ROOT / '.local') as folder:
            built = asl.packager.build(Path(folder) / 'trial.zip')
            script = '''
import sys,json
sys.path.insert(0,sys.argv[1])
from datetime import datetime
from unittest.mock import patch
from dr_precheck import handlers as h,workflow as w,phase_delivery
from dr_precheck.storage import FileStore
with patch.object(h,'configured_store',return_value=FileStore(sys.argv[2])),patch.object(w,'utcnow',return_value=datetime.fromisoformat(sys.argv[4])):
    event={'run':json.loads(sys.argv[3]),'check_id':'DELIVERY_CONFIG'}
    assert h.check_handler(event,None)['status']=='NOT_VERIFIED'
    report=h.finalize_handler({'run':event['run']},None)['report']
assert report['execution_gate']=='HOLD' and report['recovery_authorized'] is False
assert len(report['phase_evidence']['required_unverified_checks'])==4
print('TRIAL_ZIP_HOLD_OK')
'''
            result = subprocess.run([sys.executable, '-I', '-c', script, built['archive'], self.temp.name,
                                     json.dumps(self.handle), NOW.isoformat()], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('TRIAL_ZIP_HOLD_OK', result.stdout)


if __name__ == '__main__': unittest.main()
