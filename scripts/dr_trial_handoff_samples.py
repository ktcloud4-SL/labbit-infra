#!/usr/bin/env python3
"""Replay committed SYNTHETIC handoff fixtures offline. Never calls AWS or Slack.

This harness is not a Lambda handler, uploader or independent QA implementation.
The expected JSON files are reviewed fixtures, never updated by this verifier.
"""
import argparse
import copy
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'aws/lambda'))
from dr_precheck import contract as c, workflow as w, phase_delivery as phase
from dr_precheck.storage import ConflictError, checked_bytes, checked_key

DIRECTORY = ROOT / 'runbooks/inputs/dr-trial-handoff'
CASE_SCHEMA = 'labbit.dr.synthetic-handoff-case.v1-proposal'
OUTPUT_SCHEMA = 'labbit.dr.synthetic-handoff-output.v1-proposal'


class MemoryStore:
    """In-memory bytes only; the synthetic S3 URI is a label, never dereferenced."""
    def __init__(self): self.objects = {}

    def uri(self, key): return 's3://synthetic-dr-evidence/precheck/' + checked_key(key)

    def get(self, key): return self.objects.get(checked_key(key))

    def put_once(self, key, raw):
        checked_key(key); checked_bytes(raw)
        if key in self.objects and self.objects[key] != raw: raise ConflictError('ARTIFACT_CONFLICT')
        self.objects[key] = raw


def replay(case):
    if (not isinstance(case, dict) or case.get('schema_version') != CASE_SCHEMA
            or case.get('synthetic') is not True or case.get('request', {}).get('mode') != 'READ_ONLY'
            or case.get('request', {}).get('target', {}).get('account_id') != '000000000000'
            or not c.valid_run_id(case.get('case_id'))):
        raise ValueError('SYNTHETIC_CASE_REQUIRED')
    now = c.parse_time(case['reviewed_at_utc'])
    req = copy.deepcopy(case['request'])
    store = MemoryStore()
    input_key = req['run_id'] + '/inputs/delivery.json'
    store.put_once(input_key, c.encoded(case['phase_report']))
    outcome = {'schema_version': OUTPUT_SCHEMA, 'synthetic': True, 'case_id': case['case_id'],
               'begin': None, 'delivery_claim': None, 'stored_delivery_claim': None, 'finalize': None}
    try:
        handle = w.begin(req, 'synthetic-handoff-' + req['run_id'], store, now=now)['run']
    except (ValueError, ConflictError) as error:
        outcome['begin'] = {'status': 'REJECTED', 'error_type': type(error).__name__, 'reason_code': str(error)}
    else:
        outcome['begin'] = {'status': 'ACCEPTED', 'run': handle}
        for check_id in c.CHECKS:
            claim = w.check_and_record(handle, check_id, store, now=now,
                identity_collector=lambda request, **kw: copy.deepcopy(case['identity_observation']),
                replica_collector=lambda request, **kw: copy.deepcopy(case['replica_observation']))
            if check_id == 'DELIVERY_CONFIG': outcome['delivery_claim'] = claim
        key = req['run_id'] + '/checks/DELIVERY_CONFIG.json'
        record = json.loads(store.get(key))
        mutation = case.get('after_check', 'none')
        if mutation == 'claim_ref':
            record['claim']['evidence']['ref'] = store.uri('foreign-run/evidence/DELIVERY_CONFIG.json')
        elif mutation == 'claim_hash':
            record['claim']['evidence']['sha256'] = 'f' * 64
        elif mutation != 'none': raise ValueError('UNKNOWN_SAMPLE_MUTATION')
        # Explicit corrupt-store simulation only. Production put_once is not bypassed.
        store.objects[key] = c.encoded(record)
        outcome['stored_delivery_claim'] = record['claim']
        with patch.object(w.uuid, 'uuid4', return_value=SimpleNamespace(hex='0' * 32)):
            result = w.finalize(handle, store, now=now)
        outcome['finalize'] = {k: result[k] for k in ('report', 'report_ref', 'report_sha256')}
    outcome['artifacts'] = {key: {'ref': store.uri(key), 'sha256': c.digest(raw), 'body': json.loads(raw)}
        for key, raw in sorted(store.objects.items()) if '/notifications/' not in key}
    return outcome


def read_json(path):
    # Fixture files include multiple bounded artifacts, not a single Lambda event.
    raw = path.read_bytes()
    if not 0 < len(raw) <= 512000: raise ValueError('FIXTURE_SIZE_INVALID')
    return json.loads(raw)


def verify_plan_binding(case, output, plan):
    """Check the separately declared plan, not just replay vs generated goldens."""
    request = case['request']
    which = request['trial']['phase']
    target = {**plan['target_identity'], 'stage': phase.PHASES[which]}
    trial = {k: plan[k] for k in ('trial_id', 'run_ids', 'activation_replicas')}
    trial['phase'] = which
    anchor = {k: plan[k] for k in ('trial_id', 'run_ids', 'activation_replicas',
                                  'target_identity', 'plan_ref', 'max_age_seconds')}
    anchor['schema_version'] = 'labbit.dr.trial.v0.1-proposal'
    report = output['finalize']['report']
    if (request['target'] != target or request['trial'] != trial
            or request['run_id'] != plan['run_ids'][which]
            or any(request[k] != plan[k] for k in ('plan_ref', 'max_age_seconds'))
            or report['run_id'] != request['run_id'] or report['phase_evidence']['trial'] != trial
            or output['artifacts'][request['run_id'] + '/manifest.json']['body']['target'] != target
            or output['artifacts']['trials/' + plan['trial_id'] + '/trial.json']['body'] != anchor):
        raise ValueError('SAMPLE_PLAN_BINDING_MISMATCH')


def verify(directory=DIRECTORY):
    directory = Path(directory)
    manifest = read_json(directory / 'manifest.json')
    verified = []
    outputs = {}
    normal_phases = []
    names = {'manifest.json', 'README.md'}
    for item in manifest['cases']:
        for field in ('input', 'expected'):
            name = item[field]
            if not isinstance(name, str) or re.fullmatch(r'[a-z0-9-]+\.(input|expected)\.json', name) is None:
                raise ValueError('INVALID_FIXTURE_PATH')
            if name in names: raise ValueError('DUPLICATE_FIXTURE_PATH')
            names.add(name)
        case = read_json(directory / item['input'])
        expected = read_json(directory / item['expected'])
        if item['case_id'] != case['case_id'] or replay(case) != expected:
            raise ValueError('SAMPLE_RESULT_MISMATCH:' + item['case_id'])
        if item['kind'] in ('NORMAL', 'INDEPENDENT_QA_SETUP'):
            verify_plan_binding(case, expected, manifest['trial_plan'])
        if item['kind'] == 'NORMAL': normal_phases.append(case['request']['trial']['phase'])
        outputs[item['expected']] = expected
        verified.append(item['case_id'])
    if len(normal_phases) != 3 or set(normal_phases) != set(phase.PHASES):
        raise ValueError('NORMAL_PHASE_SET_INVALID')
    # Cross-phase order is an external QA expectation, not a team runtime gate.
    qa_input = read_json(directory / 'qa-order-reversed.input.json')
    qa_expected = read_json(directory / 'qa-order-reversed.expected.json')
    names.update(('qa-order-reversed.input.json', 'qa-order-reversed.expected.json'))
    phase_outputs = qa_input.get('phase_outputs')
    expected_names = {x['expected'] for x in manifest['cases']}
    if (not isinstance(phase_outputs, dict) or set(phase_outputs) != set(phase.PHASES)
            or any(not isinstance(name, str) or name not in expected_names for name in phase_outputs.values())):
        raise ValueError('QA_ORDER_REFERENCES_INVALID')
    if (len(set(phase_outputs.values())) != 3 or qa_input['trial_id'] != manifest['trial_plan']['trial_id']
            or any(outputs[name]['finalize'] is None
                   or outputs[name]['finalize']['report']['phase_evidence']['trial'] != {
                       **{k: manifest['trial_plan'][k] for k in ('trial_id', 'run_ids', 'activation_replicas')},
                       'phase': which}
                   or outputs[name]['finalize']['report']['run_id'] != manifest['trial_plan']['run_ids'][which]
                   for which, name in phase_outputs.items())):
        raise ValueError('QA_ORDER_PHASE_BINDING_MISMATCH')
    pre = read_json(directory / qa_input['phase_outputs']['pre-activation'])
    active = read_json(directory / qa_input['phase_outputs']['post-activation'])
    if (qa_expected['scope'] != 'INDEPENDENT_QA_EXPECTATION_ONLY'
            or qa_expected['expected_qa_status'] != 'HOLD'
            or c.parse_time(active['finalize']['report']['phase_evidence']['observed_at_utc'])
               >= c.parse_time(pre['finalize']['report']['phase_evidence']['observed_at_utc'])
            or any(read_json(directory / name)['finalize']['report']['phase_evidence']['cross_phase_order_verified']
                   is not False for name in qa_input['phase_outputs'].values())):
        raise ValueError('QA_ORDER_EXPECTATION_INVALID')
    if {p.name for p in directory.iterdir()} != names: raise ValueError('UNEXPECTED_FIXTURE_FILES')
    return {'synthetic': True, 'runtime_pairs_verified': len(verified), 'independent_qa_order_cases': 1,
            'execution_gate': 'HOLD', 'cloud_calls': 0, 'slack_posts': 0}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try: print(json.dumps(verify())); return 0
    except Exception: print('HANDOFF_SAMPLE_VERIFICATION_FAILED', file=sys.stderr); return 2


if __name__ == '__main__': raise SystemExit(main())
