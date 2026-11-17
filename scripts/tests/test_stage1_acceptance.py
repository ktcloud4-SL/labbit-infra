"""Agreed limited-test Plan, independent TTLs and historical references; offline only."""
import copy
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'aws/lambda')]
import dr_trial_handoff_samples as handoff
from dr_precheck import contract as c, workflow as w, replica_metadata as replica

PLAN_PATH = ROOT / 'runbooks/inputs/dr-stage1-limited-trial.plan.json'
REFERENCE = ROOT / 'runbooks/evidence/2026-11-11-LBT-60-stage1-reference'


class Stage1AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN_PATH.read_bytes())
        self.case = json.loads((handoff.DIRECTORY / 'normal-pre.input.json').read_bytes())
        self.now = c.parse_time(self.case['replica_observation']['collected_at_utc'])

    def record(self, case=None):
        case = copy.deepcopy(self.case if case is None else case)
        store = handoff.MemoryStore()
        request = case['request']
        store.put_once(request['run_id'] + '/inputs/delivery.json', c.encoded(case['phase_report']))
        # Any accidental real collector invocation fails before AWS client creation.
        with patch('dr_precheck.target_identity.aws_client', side_effect=AssertionError('NO_AWS')), \
             patch.object(replica, 'aws_client', side_effect=AssertionError('NO_AWS')):
            handle = w.begin(request, 'stage1-boundary-' + request['run_id'], store, now=self.now)['run']
            claims = {check: w.check_and_record(handle, check, store, now=self.now,
                identity_collector=lambda request, **kw: copy.deepcopy(case['identity_observation']),
                replica_collector=lambda request, **kw: copy.deepcopy(case['replica_observation']))
                for check in c.CHECKS}
        return handle, store, claims

    def assert_held(self, report):
        self.assertEqual(report['execution_gate'], 'HOLD')
        self.assertFalse(report['recovery_authorized'])
        self.assertFalse(report['cloud_verified'])
        self.assertEqual({x['check_id']: x['status'] for x in report['phase_evidence']['required_unverified_checks']},
                         {name: 'NOT_VERIFIED' for name in self.plan['expected_behavior']['required_unverified']})

    def test_plan_replays_three_phases_with_one_explicit_limited_policy(self):
        self.assertEqual(self.plan['request_policy'], {'max_age_seconds': 300,
            'replica_policy': {'max_lag_seconds': 15, 'max_observation_age_seconds': 180}})
        self.assertTrue(self.plan['synthetic'])
        self.assertTrue(self.plan['not_an_execution_authorization'])
        self.assertIn('LIMITED_TEST_ONLY', self.plan['policy_scope'])
        runs = []
        for phase in self.plan['phases']:
            with self.subTest(phase=phase['phase']):
                case = json.loads((PLAN_PATH.parent / phase['input']).read_bytes())
                expected = json.loads((PLAN_PATH.parent / phase['expected']).read_bytes())
                request = case['request']
                self.assertEqual(request['mode'], 'READ_ONLY')
                self.assertEqual(request['target']['account_id'], '000000000000')
                for key, value in self.plan['request_policy'].items():
                    self.assertEqual(request[key], value)
                self.assertEqual(request['target']['stage'], phase['stage'])
                self.assertEqual(case['phase_report']['activation_profile'], phase['profile'])
                self.assertEqual(request['trial']['phase'], phase['phase'])
                output = handoff.replay(case)
                self.assertEqual(output, expected)
                handoff.verify_plan_binding(case, output, self.plan['trial_plan'])
                self.assert_held(output['finalize']['report'])
                runs.append(request['run_id'])
        self.assertEqual(len(set(runs)), 3)

    def test_metric_ttl_179_180_pass_and_181_expires_while_common_ttl_is_valid(self):
        self.case['replica_observation']['observations']['cloudwatch']['data']['timestamp_utc'] = c.stamp(self.now)
        handle, store, claims = self.record()
        self.assertEqual(claims['OSAKA_REPLICA_METADATA']['status'], 'PASS')
        for seconds, expected in ((179, 'PASS'), (180, 'PASS'), (181, 'NOT_VERIFIED')):
            with self.subTest(seconds=seconds):
                at = self.now + timedelta(seconds=seconds)
                # The common claim TTL must still pass; the inner metric TTL independently expires.
                manifest = w.manifest_for(handle, store)
                claim_review = c.inspect_check(claims['OSAKA_REPLICA_METADATA'], manifest, at, 300)
                self.assertEqual(claim_review['status'], 'PASS')
                self.assertNotIn('STALE_OR_FUTURE_OBSERVATION', claim_review['contract_issues'])
                report = w.finalize(handle, store, now=at)['report']
                check = next(x for x in report['checks'] if x['check_id'] == 'OSAKA_REPLICA_METADATA')
                evidence = next(x for x in report['evidence_checks'] if x['check_id'] == 'OSAKA_REPLICA_METADATA')
                self.assertEqual(check['status'], expected)
                self.assertEqual(evidence['status'], expected)
                if seconds == 181:
                    self.assertEqual(check['reason_code'], 'READ_ONLY_VERDICT_OR_METADATA_MISMATCH')
                self.assert_held(report)

    def test_common_ttl_299_300_pass_and_301_expires_without_extending_metric_ttl(self):
        handle, store, _ = self.record()
        for seconds, expected in ((299, 'PASS'), (300, 'PASS'), (301, 'NOT_VERIFIED')):
            with self.subTest(seconds=seconds):
                report = w.finalize(handle, store, now=self.now + timedelta(seconds=seconds))['report']
                checks = {item['check_id']: item for item in report['checks']}
                self.assertEqual(checks['TARGET_IDENTITY']['status'], expected)
                self.assertEqual('STALE_OR_FUTURE_OBSERVATION' in checks['TARGET_IDENTITY']['contract_issues'], seconds == 301)
                self.assertEqual(checks['OSAKA_REPLICA_METADATA']['status'], 'NOT_VERIFIED')
                self.assert_held(report)

    def test_lag_at_15_is_only_metadata_pass_and_just_over_is_policy_fail(self):
        for value, expected in ((14.999, 'PASS'), (15, 'PASS'), (15.001, 'FAIL')):
            with self.subTest(value=value):
                case = copy.deepcopy(self.case)
                case['replica_observation']['observations']['cloudwatch']['data']['value'] = value
                handle, store, claims = self.record(case)
                self.assertEqual(claims['OSAKA_REPLICA_METADATA']['status'], expected)
                report = w.finalize(handle, store, now=self.now)['report']
                check = next(x for x in report['checks'] if x['check_id'] == 'OSAKA_REPLICA_METADATA')
                self.assertEqual(check['status'], expected)
                if expected == 'FAIL':
                    self.assertEqual(claims['OSAKA_REPLICA_METADATA']['reason_code'], 'LAG_EXCEEDS_EXPLICIT_POLICY')
                self.assert_held(report)

    def test_known_policy_fail_survives_metric_expiry_at_finalize(self):
        self.case['replica_observation']['observations']['cloudwatch']['data']['value'] = 15.001
        handle, store, claims = self.record()
        self.assertEqual(claims['OSAKA_REPLICA_METADATA']['status'], 'FAIL')
        for seconds in (181, 301):
            with self.subTest(seconds=seconds):
                report = w.finalize(handle, store, now=self.now + timedelta(seconds=seconds))['report']
                self.assertEqual(next(x['status'] for x in report['checks'] if x['check_id'] == 'OSAKA_REPLICA_METADATA'), 'FAIL')
                self.assert_held(report)

    def test_missing_negative_future_or_stale_metric_never_becomes_idle_zero(self):
        for mode in ('missing', 'negative', 'future', 'stale', 'read-failed'):
            with self.subTest(mode=mode):
                case = copy.deepcopy(self.case)
                query = case['replica_observation']['observations']['cloudwatch']
                if mode == 'missing': query['data'].pop('value')
                elif mode == 'negative': query['data']['value'] = -1
                elif mode in ('future', 'stale'):
                    query['data']['timestamp_utc'] = c.stamp(self.now + timedelta(seconds=1 if mode == 'future' else -181))
                else:
                    query.update(query_state='QUERY_FAILED', reason_code='QUERY_FAILED', data={})
                handle, store, claims = self.record(case)
                self.assertEqual(claims['OSAKA_REPLICA_METADATA']['status'], 'NOT_VERIFIED')
                report = w.finalize(handle, store, now=self.now)['report']
                self.assertEqual(next(x['status'] for x in report['checks'] if x['check_id'] == 'OSAKA_REPLICA_METADATA'), 'NOT_VERIFIED')
                self.assert_held(report)

    def test_historical_reference_bytes_and_run01_are_not_current_phase_evidence(self):
        manifest = json.loads((REFERENCE / 'manifest.json').read_bytes())
        self.assertEqual(manifest['source_run_id'], 'osaka-app-trial-20261111-01')
        self.assertFalse(manifest['current_run_evidence'])
        self.assertFalse(manifest['collected_this_increment'])
        self.assertIn('REFERENCE_ONLY', manifest['evidence_class'])
        for item in manifest['items']:
            raw = (REFERENCE / item['path']).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), item['sha256'])
            self.assertEqual(len(raw), item['bytes'])
            self.assertIn('NOT_RAW_PROVIDER_RESPONSE', item['copy'])
        health = json.loads((REFERENCE / 'portforward-health.json').read_bytes())
        runtime = json.loads((REFERENCE / 'runtime-identity-and-mount.json').read_bytes())
        uids = {x['pod_uid'] for x in runtime['pod_owner_and_image_checks']}
        self.assertTrue(all(x['pod_uid'] in uids for x in health['health']))
        handle, store, _ = self.record()
        report = w.finalize(handle, store, now=self.now)['report']
        self.assertNotIn(manifest['source_run_id'], json.dumps(report))
        self.assert_held(report)


if __name__ == '__main__':
    unittest.main()
