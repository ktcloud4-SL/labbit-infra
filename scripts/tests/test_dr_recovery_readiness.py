"""Offline boundary tests: original Finalize evidence cannot authorize recovery."""
from copy import deepcopy
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dr_recovery_readiness as readiness

TIME = '2026-11-19T02:00:00Z'


def encoded(value):
    return (json.dumps(value, sort_keys=True) + '\n').encode()


def inputs():
    trial = {'trial_id': 'synthetic-trial', 'phase': 'pre-activation',
             'run_ids': {'pre-activation': 'synthetic-pre', 'post-activation': 'synthetic-active',
                         'post-cleanup': 'synthetic-cleanup'}}
    target = dict(account_id='000000000000', region='ap-northeast-3', db_instance_id='synthetic-db',
                  source_db_arn='arn:aws:rds:ap-northeast-2:000000000000:db:synthetic-source',
                  eks_cluster_name='synthetic-cluster', gitops_revision='a' * 40, stage='prepared')
    ext = dict(plan_ref='synthetic-plan', schema_version='labbit.dr.preflight.v0.1-proposal')
    reference = {'ref': 's3://synthetic-evidence/synthetic-pre/inputs/delivery.json', 'sha256': 'b' * 64}
    manifest = dict(run_id='synthetic-pre', target=target, extensions=ext, mode='READ_ONLY',
                    execution_gate='HOLD', recovery_authorized=False, max_age_seconds=300,
                    replica_policy={'max_lag_seconds': 15, 'max_observation_age_seconds': 180},
                    created_at_utc=TIME, trial=trial, delivery_input=reference, trial_evidence=deepcopy(reference))
    report = dict(run_id='synthetic-pre', extensions=ext, mode='READ_ONLY', execution_gate='HOLD',
                  recovery_authorized=False, cloud_verified=False, precheck_status='HOLD', review_status='HOLD',
                  reviewed_at_utc=TIME,
                  checks=[{'check_id': c, 'status': s, 'observed_at_utc': TIME} for c, s in
                          zip(readiness.CHECKS, ['PASS', 'FAIL', 'NOT_VERIFIED'])],
                  phase_evidence={'trial': trial, 'input_evidence': reference, 'trial_evidence': deepcopy(reference),
                                  'status': 'NOT_VERIFIED', 'required_unverified_checks':
                                  [{'check_id': c, 'status': 'NOT_VERIFIED'} for c in readiness.UNVERIFIED]})
    plan = dict(schema='labbit.dr.recovery-readiness-plan.v0.1-proposal', mode='OFFLINE_REVIEW',
                run_id='synthetic-pre', plan_ref='synthetic-plan', target=deepcopy(target),
                manifest_sha256=readiness.sha(encoded(manifest)), finalize_sha256=readiness.sha(encoded(report)),
                execution_gate='HOLD', recovery_authorized=False, execute_aws=False, execute_slack=False)
    return plan, manifest, report


class ReadinessBoundaries(unittest.TestCase):
    def test_packet_verifier_rejects_tested_source_path_escape_before_read(self):
        path = Path(__file__).resolve().parents[2] / 'runbooks/evidence/2026-11-19-LBT-60-recovery-readiness/verify_packet.py'
        spec = importlib.util.spec_from_file_location('stage3_packet_verifier', path)
        verifier = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(verifier)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            packet = root / 'packet'; packet.mkdir()
            read, resolve = Path.read_bytes, Path.resolve
            def resolve_link(path, *args, **kwargs):
                return root.parent / 'outside.json' if path == root / 'resolved-link.json' else resolve(path, *args, **kwargs)
            for name in ('../outside.json', str(root.parent / 'outside.json'), 'C:outside.json', 'C:/outside.json', '..\\outside.json', 'resolved-link.json'):
                with self.subTest(name=name):
                    (packet / 'validation.json').write_text(json.dumps({'inventory': [], 'tested_sources': [{'path': name, 'sha256': '0'*64}]}))
                    reads = []
                    def guarded(path):
                        reads.append(path)
                        return read(path)
                    with patch.object(Path, 'read_bytes', guarded), patch.object(Path, 'resolve', resolve_link):
                        with self.assertRaises(AssertionError): verifier.verify(root, packet)
                    self.assertEqual(reads, [packet / 'validation.json'])

    def test_committed_sample_matches_expected_blocked_report(self):
        folder = Path(__file__).resolve().parents[2] / 'runbooks/inputs/dr-recovery-readiness'
        plan = (folder / 'plan.json').read_bytes()
        actual = readiness.inspect(plan, (folder / 'manifest.json').read_bytes(),
                                   (folder / 'finalize.json').read_bytes(), readiness.sha(plan), now_utc=TIME)
        self.assertEqual(actual, json.loads((folder / 'expected.json').read_bytes()))

    def inspect(self, plan=None, manifest=None, report=None, at=TIME):
        original = inputs()
        plan, manifest, report = [deepcopy(x) for x in (
            original[0] if plan is None else plan, original[1] if manifest is None else manifest,
            original[2] if report is None else report)]
        plan['manifest_sha256'] = readiness.sha(encoded(manifest))
        plan['finalize_sha256'] = readiness.sha(encoded(report))
        raw = encoded(plan)
        return readiness.inspect(raw, encoded(manifest), encoded(report), readiness.sha(raw), now_utc=at)

    def test_valid_historical_review_preserves_fail_and_has_no_live_or_simulation_action(self):
        with patch('socket.socket', side_effect=AssertionError('NO_NETWORK')), \
             patch('subprocess.Popen', side_effect=AssertionError('NO_PROCESS')), \
             patch('sqlite3.connect', side_effect=AssertionError('NO_SIMULATION_RUN')):
            result = self.inspect()
        self.assertEqual(result['readiness_status'], 'BLOCKED')
        self.assertEqual(result['execution_gate'], 'HOLD')
        self.assertIs(result['recovery_authorized'], False)
        self.assertIs(result['cloud_verified'], False)
        self.assertEqual(result['remaining_not_verified'], readiness.UNVERIFIED)
        self.assertEqual(result['preserved_failures'], [{'check_id': 'OSAKA_REPLICA_METADATA', 'status': 'FAIL'}])
        self.assertEqual(len(result['modeled_stages']), 22)
        self.assertTrue(all(s['live_execution_allowed'] is False for s in result['modeled_stages']))
        self.assertEqual((result['real_operations'], result['slack_sends']), (0, 0))

    def test_replica_and_common_ttl_boundaries_are_separate_and_do_not_clear_fail(self):
        start = datetime.fromisoformat(TIME.replace('Z', '+00:00'))
        for age, lag, common in [(180, 'FRESH', 'FRESH'), (181, 'NOT_VERIFIED', 'FRESH'),
                                 (300, 'NOT_VERIFIED', 'FRESH'), (301, 'NOT_VERIFIED', 'NOT_VERIFIED')]:
            with self.subTest(age=age):
                result = self.inspect(at=(start + timedelta(seconds=age)).isoformat().replace('+00:00', 'Z'))
                self.assertEqual([c['status'] for c in result['observation_freshness']], [common, lag, common])
                self.assertEqual(result['preserved_failures'][0]['status'], 'FAIL')
        self.assertIn('NOT_RAW_CLOUDWATCH', result['freshness_scope'])

    def test_missing_or_future_timestamp_is_unverified_not_fresh(self):
        for observed in [None, 'not-a-time', '2026-11-19T02:00:01Z']:
            p, m, r = inputs(); r['checks'][1]['observed_at_utc'] = observed
            self.assertEqual(self.inspect(p, m, r)['observation_freshness'][1]['status'], 'NOT_VERIFIED')

    def test_hash_pins_reject_modified_source_before_accepting_context(self):
        p, m, r = inputs(); raw = encoded(p)
        with self.assertRaisesRegex(readiness.InvalidHandoff, 'REVIEW_PLAN_HASH_MISMATCH'):
            readiness.inspect(raw, encoded(m), encoded(r), '0' * 64, now_utc=TIME)
        with self.assertRaisesRegex(readiness.InvalidHandoff, 'SOURCE_HASH_MISMATCH'):
            readiness.inspect(raw, encoded(m) + b' ', encoded(r), readiness.sha(raw), now_utc=TIME)

    def test_run_target_plan_and_phase_bindings_reject_cross_run_evidence(self):
        for mutation in ['run', 'target', 'plan', 'phase-run', 'duplicate-run', 'stage', 'reference']:
            with self.subTest(mutation=mutation):
                p, m, r = inputs()
                if mutation == 'run': r['run_id'] = 'other'
                elif mutation == 'target': m['target']['db_instance_id'] = 'other-db'
                elif mutation == 'plan': r['extensions']['plan_ref'] = 'other-plan'
                elif mutation == 'phase-run': r['phase_evidence']['trial']['run_ids']['pre-activation'] = 'other'
                elif mutation == 'duplicate-run': m['trial']['run_ids']['post-cleanup'] = 'synthetic-pre'
                elif mutation == 'stage': p['target']['stage'] = m['target']['stage'] = 'active'
                elif mutation == 'reference': r['phase_evidence']['input_evidence'] = {'ref': 's3://other', 'sha256': 'c' * 64}
                with self.assertRaises(readiness.InvalidHandoff): self.inspect(p, m, r)

    def test_source_gate_promotion_or_missing_safety_gates_is_rejected(self):
        for field in ['recovery_authorized', 'cloud_verified', 'execution_gate', 'missing-four', 'all-pass']:
            p, m, r = inputs()
            if field in ('recovery_authorized', 'cloud_verified'): r[field] = True
            elif field == 'execution_gate': r[field] = 'GO'
            elif field == 'missing-four': r['phase_evidence']['required_unverified_checks'].pop()
            else:
                for c in r['checks']: c['status'] = 'PASS'
                r['precheck_status'] = 'READY_FOR_HUMAN_REVIEW'
            with self.assertRaises(readiness.InvalidHandoff): self.inspect(p, m, r)

    def test_policy_relaxation_unknown_check_or_duplicate_check_is_rejected(self):
        for field in ['lag', 'ttl', 'common', 'boolean', 'check', 'duplicate']:
            p, m, r = inputs()
            if field == 'lag': m['replica_policy']['max_lag_seconds'] = 300
            elif field == 'ttl': m['replica_policy']['max_observation_age_seconds'] = 300
            elif field == 'common': m['max_age_seconds'] = 301
            elif field == 'boolean': m['max_age_seconds'] = True
            elif field == 'check': r['checks'][1]['check_id'] = 'UNKNOWN'
            else: r['checks'][1] = deepcopy(r['checks'][0])
            with self.assertRaises(readiness.InvalidHandoff): self.inspect(p, m, r)

    def test_duplicate_nonfinite_oversized_and_deep_json_are_rejected(self):
        for raw in [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}', b'x' * (readiness.MAX_BYTES + 1),
                    b'{"a":' + b'[' * 2000 + b'0' + b']' * 2000 + b'}']:
            with self.assertRaises(readiness.InvalidHandoff): readiness.decode(raw)

    def test_cli_is_create_only_and_failure_does_not_expose_paths_or_source_content(self):
        p, m, r = inputs()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, obj in [('plan', p), ('manifest', m), ('finalize', r)]:
                (root / name).write_bytes(encoded(obj))
            output = root / 'result.json'
            args = ['--plan', str(root / 'plan'), '--plan-sha256', readiness.sha(encoded(p)),
                    '--manifest', str(root / 'manifest'), '--finalize', str(root / 'finalize'), '--output', str(output)]
            with redirect_stdout(io.StringIO()): self.assertEqual(readiness.main(args), 0)
            first = output.read_bytes()
            stream = io.StringIO()
            with redirect_stdout(stream): self.assertEqual(readiness.main(args), 2)
            self.assertEqual(output.read_bytes(), first)
            self.assertNotIn(directory, stream.getvalue())
            self.assertIn('LOCAL_HANDOFF_REVIEW_FAILED', stream.getvalue())


if __name__ == '__main__':
    unittest.main()
