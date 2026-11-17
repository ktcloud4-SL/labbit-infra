"""Frozen handoff data vs real workflow, with independent behavioral assertions."""
import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import dr_trial_handoff_samples as s
from dr_precheck import contract as c, phase_delivery as phase


class HandoffSamplesTests(unittest.TestCase):
    def load(self, name): return s.read_json(s.DIRECTORY / name)

    def replay(self, cid): return s.replay(self.load(cid + '.input.json'))

    def test_all_committed_expected_pairs_replay_without_any_sdk_client(self):
        # A native SDK invocation, if introduced accidentally, must fail the test.
        from dr_precheck import target_identity
        with patch.object(target_identity, 'aws_client', side_effect=AssertionError('NETWORK_FORBIDDEN')):
            self.assertEqual(s.verify()['runtime_pairs_verified'], 14)

    def test_normal_series_has_stable_trial_identity_unique_runs_and_ordered_observations(self):
        outputs = [self.replay(name) for name in ('normal-pre', 'normal-active', 'normal-cleanup')]
        reports = [x['finalize']['report'] for x in outputs]
        self.assertEqual(len({x['run_id'] for x in reports}), 3)
        self.assertEqual([x['phase_evidence']['trial']['phase'] for x in reports], list(phase.PHASES))
        targets = [x['artifacts'][x['finalize']['report']['run_id'] + '/manifest.json']['body']['target']
                   for x in outputs]
        self.assertEqual([x['stage'] for x in targets], ['prepared','active','prepared'])
        anchors = [x['phase_evidence']['trial_evidence'] for x in reports]
        self.assertEqual(anchors, [anchors[0]] * 3)
        self.assertEqual([x['phase_evidence']['observed_at_utc'] for x in reports],
                         ['2026-11-11T00:00:00Z','2026-11-11T00:01:00Z','2026-11-11T00:02:00Z'])
        for name, report in zip(('normal-pre','normal-active','normal-cleanup'), reports):
            self.assertEqual([x['status'] for x in report['checks']], ['PASS','PASS','NOT_VERIFIED'])
            self.assertEqual(sum(x['status']=='PASS' for x in self.load(name+'.input.json')['phase_report']['checks']), 10)
            self.assertEqual(report['precheck_status'], 'HOLD')
            self.assertEqual(report['execution_gate'], 'HOLD')
            self.assertEqual(report['evidence_review'], 'LOCAL_BYTES_MATCH_CLAIMS_ONLY')
            self.assertFalse(report['recovery_authorized']); self.assertFalse(report['cloud_verified'])

    def test_every_accepted_case_keeps_four_required_unverified_and_no_attestation(self):
        for entry in self.load('manifest.json')['cases']:
            out = self.replay(entry['case_id'])
            if out['begin']['status'] != 'ACCEPTED': continue
            report = out['finalize']['report']; detail = report['phase_evidence']
            self.assertEqual(report['execution_gate'], 'HOLD')
            self.assertFalse(report['recovery_authorized']); self.assertFalse(report['cloud_verified'])
            self.assertEqual({x['check_id']:x['status'] for x in detail['required_unverified_checks']},
                             {x:'NOT_VERIFIED' for x in phase.UNVERIFIED})
            for field in ('provider_provenance_verified','cleanup_ownership_verified','cross_phase_order_verified'):
                self.assertIs(detail[field], False)

    def test_begin_rejection_has_no_fabricated_report_or_run_manifest(self):
        for cid, reason in (('negative-run-duplicate','INVALID_TRIAL_REQUEST'),
                            ('negative-input-ref','INVALID_DELIVERY_PLAN_OR_INPUT')):
            out = self.replay(cid)
            self.assertEqual(out['begin'], {'status':'REJECTED','error_type':'ValueError','reason_code':reason})
            self.assertIsNone(out['finalize']); self.assertIsNone(out['delivery_claim'])
            self.assertEqual(len(out['artifacts']), 1)  # only the preloaded input

    def test_context_or_safety_failure_is_not_trusted_even_with_matching_input_hash(self):
        for cid in ('negative-target-mismatch','negative-safety-pass'):
            case = self.load(cid+'.input.json')
            self.assertEqual(c.digest(c.encoded(case['phase_report'])), case['request']['delivery_input']['sha256'])
            out = s.replay(case)
            self.assertEqual(out['delivery_claim']['status'], 'NOT_VERIFIED')
            self.assertEqual(out['delivery_claim']['reason_code'], 'PHASE_INPUT_CONTEXT_OR_FORMAT_INVALID')

    def test_input_hash_mismatch_is_a_distinct_fail(self):
        out = self.replay('negative-input-hash')
        self.assertEqual(out['delivery_claim']['status'], 'FAIL')
        self.assertEqual(out['delivery_claim']['reason_code'], 'PHASE_INPUT_HASH_MISMATCH')
        self.assertEqual(out['finalize']['report']['checks'][2]['status'], 'FAIL')

    def test_claim_ref_and_hash_tampering_are_distinct_finalize_results(self):
        for cid, status, reason in (('negative-claim-ref','NOT_VERIFIED','EVIDENCE_RUN_BINDING_MISMATCH'),
                                   ('negative-claim-hash','FAIL','EVIDENCE_HASH_MISMATCH')):
            out = self.replay(cid)
            self.assertNotEqual(out['delivery_claim']['evidence'],out['stored_delivery_claim']['evidence'])
            self.assertEqual(out['finalize']['report']['checks'][2]['status'],status)
            self.assertEqual(out['finalize']['report']['checks'][2]['reason_code'],reason)

    def test_stale_future_and_known_metadata_failure_remain_separate(self):
        for cid in ('negative-expired-observation','negative-future-observation'):
            out = self.replay(cid)
            self.assertEqual(out['delivery_claim']['status'],'NOT_VERIFIED')
            self.assertEqual(out['delivery_claim']['reason_code'],'PHASE_OBSERVATION_NOT_FRESH_OR_INCOMPLETE')
        out = self.replay('negative-metadata-fail')
        self.assertEqual(out['delivery_claim']['status'],'FAIL')
        self.assertEqual(out['delivery_claim']['reason_code'],'PHASE_METADATA_FAILURE_RECORDED')
        self.assertEqual(out['finalize']['report']['checks'][2]['status'],'FAIL')

    def test_artifact_hashes_are_of_exact_encoded_body_and_final_report_bytes(self):
        for item in self.load('manifest.json')['cases']:
            out = self.load(item['expected'])
            for artifact in out['artifacts'].values():
                self.assertEqual(c.digest(c.encoded(artifact['body'])),artifact['sha256'])
            if out['finalize']:
                final=out['finalize']
                self.assertEqual(c.digest(c.encoded(final['report'])),final['report_sha256'])
                self.assertEqual(final['report'],next(x['body'] for x in out['artifacts'].values() if x['ref']==final['report_ref']))

    def test_reversed_order_is_explicitly_external_qa_and_not_runtime_enforced(self):
        active=self.replay('qa-active-before-pre')['finalize']['report']
        pre=self.replay('normal-pre')['finalize']['report']
        self.assertLess(c.parse_time(active['phase_evidence']['observed_at_utc']), c.parse_time(pre['phase_evidence']['observed_at_utc']))
        expected=self.load('qa-order-reversed.expected.json')
        self.assertEqual(expected['scope'],'INDEPENDENT_QA_EXPECTATION_ONLY')
        self.assertEqual(expected['expected_qa_status'],'HOLD')
        self.assertFalse(expected['team_executor_enforces_phase_order'])
        self.assertFalse(expected['personal_qa_execution_performed'])

    def test_verifier_rejects_modified_expected_and_foreign_qa_path(self):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)/'samples';shutil.copytree(s.DIRECTORY,directory)
            path=directory/'normal-pre.expected.json';original=path.read_bytes()
            value=json.loads(original);value['begin']['status']='PASS';path.write_bytes(c.encoded(value))
            with self.assertRaisesRegex(ValueError,'SAMPLE_RESULT_MISMATCH'):s.verify(directory)
            path.write_bytes(original)
            path=directory/'qa-order-reversed.input.json';value=json.loads(path.read_bytes())
            value['phase_outputs']['pre-activation']='../outside.json';path.write_bytes(c.encoded(value))
            with self.assertRaisesRegex(ValueError,'QA_ORDER_REFERENCES_INVALID'):s.verify(directory)

    def test_verifier_rejects_contradictory_manifest_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)/'samples';shutil.copytree(s.DIRECTORY,directory)
            path=directory/'manifest.json';value=json.loads(path.read_bytes())
            value['trial_plan']['target_identity']['eks_cluster_name']='contradictory-target'
            path.write_bytes(c.encoded(value))
            with self.assertRaisesRegex(ValueError,'SAMPLE_PLAN_BINDING_MISMATCH'):s.verify(directory)

    def test_verifier_rejects_duplicate_or_mislabelled_qa_phases(self):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)/'samples';shutil.copytree(s.DIRECTORY,directory)
            path=directory/'qa-order-reversed.input.json';original=json.loads(path.read_bytes())
            for wrong in ('normal-pre.expected.json', 'normal-active.expected.json'):
                value=copy.deepcopy(original)
                value['phase_outputs']['post-cleanup']=wrong;path.write_bytes(c.encoded(value))
                with self.assertRaisesRegex(ValueError,'QA_ORDER_PHASE_BINDING_MISMATCH'):s.verify(directory)


if __name__=='__main__':unittest.main()
