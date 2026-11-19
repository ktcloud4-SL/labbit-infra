#!/usr/bin/env python3
"""Offline Finalize handoff review only; never creates or advances a recovery RUN."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re

import dr_recovery_model as model

UNVERIFIED = ['REQUIRED_SETTINGS', 'RUNTIME_PROVENANCE', 'SERVICE_FUNCTIONS', 'SINGLE_WRITER']
CHECKS = ['TARGET_IDENTITY', 'OSAKA_REPLICA_METADATA', 'DELIVERY_CONFIG']
TARGET_FIELDS = {'account_id', 'region', 'db_instance_id', 'source_db_arn',
                 'eks_cluster_name', 'gitops_revision', 'stage'}
MAX_BYTES = 131072


class InvalidHandoff(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise InvalidHandoff(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, 'INPUT_SIZE_INVALID')

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'DUPLICATE_JSON_KEY')
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=pairs,
                           parse_constant=lambda _: require(False, 'NONFINITE_JSON'))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InvalidHandoff('INPUT_JSON_INVALID') from None
    require(type(value) is dict, 'INPUT_OBJECT_REQUIRED')
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        require(depth <= 32, 'INPUT_DEPTH_INVALID')
        require(not isinstance(item, float) or math.isfinite(item), 'NONFINITE_JSON')
        if isinstance(item, dict):
            pending.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            pending.extend((v, depth + 1) for v in item)
    return value


def utc(value):
    require(type(value) is str and len(value) <= 40 and value.endswith('Z'), 'UTC_INVALID')
    try:
        result = datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError:
        raise InvalidHandoff('UTC_INVALID') from None
    require(result.tzinfo == timezone.utc, 'UTC_INVALID')
    return result


def fresh(observed, at, limit):
    try:
        age = (at - utc(observed)).total_seconds()
    except InvalidHandoff:
        return {'status': 'NOT_VERIFIED', 'reason_code': 'OBSERVATION_TIME_UNAVAILABLE'}
    if age < 0:
        return {'status': 'NOT_VERIFIED', 'reason_code': 'OBSERVATION_IN_FUTURE'}
    if age > limit:
        return {'status': 'NOT_VERIFIED', 'reason_code': 'OBSERVATION_EXPIRED'}
    return {'status': 'FRESH', 'reason_code': 'WITHIN_DECLARED_TTL'}


def inspect(plan_raw, manifest_raw, finalize_raw, expected_plan_sha256, *, now_utc):
    """Validate local pinned context; every valid input still returns BLOCKED/HOLD."""
    require(sha(plan_raw) == expected_plan_sha256, 'REVIEW_PLAN_HASH_MISMATCH')
    plan = decode(plan_raw)
    require(set(plan) == {'schema', 'mode', 'run_id', 'plan_ref', 'target', 'manifest_sha256',
                         'finalize_sha256', 'execution_gate', 'recovery_authorized', 'execute_aws',
                         'execute_slack'}, 'REVIEW_PLAN_SCHEMA_INVALID')
    require(plan['schema'] == 'labbit.dr.recovery-readiness-plan.v0.1-proposal'
            and plan['mode'] == 'OFFLINE_REVIEW', 'OFFLINE_REVIEW_REQUIRED')
    require(plan['execution_gate'] == 'HOLD' and all(plan[k] is False for k in
            ('recovery_authorized', 'execute_aws', 'execute_slack')), 'LIVE_AUTHORITY_FORBIDDEN')
    for field in ('run_id', 'plan_ref'):
        require(type(plan[field]) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', plan[field]), 'CONTEXT_ID_INVALID')
    target = plan['target']
    require(type(target) is dict and set(target) == TARGET_FIELDS
            and all(type(v) is str and 0 < len(v) <= 256 for v in target.values()), 'TARGET_INVALID')
    require(re.fullmatch(r'[0-9]{12}', target['account_id']) and target['region'] == 'ap-northeast-3'
            and target['stage'] in ('prepared', 'active') and re.fullmatch(r'[0-9a-f]{40}', target['gitops_revision']), 'TARGET_INVALID')
    for name, raw in [('manifest_sha256', manifest_raw), ('finalize_sha256', finalize_raw)]:
        require(type(plan[name]) is str and re.fullmatch(r'[0-9a-f]{64}', plan[name])
                and sha(raw) == plan[name], 'SOURCE_HASH_MISMATCH')
    manifest, report = decode(manifest_raw), decode(finalize_raw)
    at = utc(now_utc)
    require(manifest.get('run_id') == report.get('run_id') == plan['run_id']
            and manifest.get('target') == target, 'RUN_OR_TARGET_MISMATCH')
    extensions = manifest.get('extensions')
    require(type(extensions) is dict and report.get('extensions') == extensions
            and extensions.get('plan_ref') == plan['plan_ref']
            and extensions.get('schema_version') == 'labbit.dr.preflight.v0.1-proposal', 'PLAN_BINDING_MISMATCH')
    require(all(obj.get('mode') == 'READ_ONLY' and obj.get('execution_gate') == 'HOLD'
                and obj.get('recovery_authorized') is False for obj in (manifest, report))
            and report.get('cloud_verified') is False, 'SOURCE_AUTHORITY_INVALID')
    require(report.get('precheck_status') in ('HOLD', 'READY_FOR_HUMAN_REVIEW')
            and report.get('review_status') in ('HOLD', 'CLAIMS_COMPLETE_FOR_HUMAN_REVIEW'), 'SOURCE_STATUS_INVALID')
    require(type(manifest.get('max_age_seconds')) is int and 0 < manifest['max_age_seconds'] <= 300
            and manifest.get('replica_policy') == {'max_lag_seconds': 15, 'max_observation_age_seconds': 180}, 'POLICY_INVALID')
    created, reviewed = utc(manifest.get('created_at_utc')), utc(report.get('reviewed_at_utc'))
    require(created <= reviewed, 'REPORT_BEFORE_RUN')
    checks = report.get('checks')
    require(type(checks) is list and len(checks) == 3
            and all(type(c) is dict for c in checks)
            and [c.get('check_id') for c in checks] == CHECKS
            and all(c.get('status') in ('PASS', 'FAIL', 'NOT_VERIFIED') for c in checks), 'CHECK_SET_INVALID')
    require(report.get('precheck_status') == report.get('review_status') == 'HOLD', 'SOURCE_STATUS_CONTRADICTION')
    phase = report.get('phase_evidence')
    require(type(phase) is dict and phase.get('trial') == manifest.get('trial')
            and type(phase.get('trial')) is dict and phase.get('input_evidence') == manifest.get('delivery_input')
            and phase.get('trial_evidence') == manifest.get('trial_evidence'), 'PHASE_BINDING_MISMATCH')
    trial = phase['trial']
    require(trial.get('phase') in ('pre-activation', 'post-activation', 'post-cleanup')
            and type(trial.get('run_ids')) is dict
            and set(trial['run_ids']) == {'pre-activation', 'post-activation', 'post-cleanup'}
            and all(type(v) is str for v in trial['run_ids'].values())
            and len(set(trial['run_ids'].values())) == 3
            and trial['run_ids'].get(trial['phase']) == plan['run_id'], 'PHASE_RUN_MISMATCH')
    require(target['stage'] == ('active' if trial['phase'] == 'post-activation' else 'prepared'), 'PHASE_TARGET_STAGE_MISMATCH')
    missing = phase.get('required_unverified_checks')
    require(type(missing) is list and len(missing) == 4 and all(type(c) is dict for c in missing)
            and [c.get('check_id') for c in missing] == UNVERIFIED
            and all(c.get('status') == 'NOT_VERIFIED' for c in missing), 'FOUR_GATES_MUST_REMAIN_UNVERIFIED')
    require(phase.get('status') in ('FAIL', 'NOT_VERIFIED')
            and checks[2]['status'] == phase['status'], 'PHASE_STATUS_CONTRADICTION')
    for reference in (manifest.get('delivery_input'), manifest.get('trial_evidence')):
        require(type(reference) is dict and set(reference) == {'ref', 'sha256'}
                and type(reference['ref']) is str and reference['ref'].startswith('s3://')
                and len(reference['ref']) <= 1024 and type(reference['sha256']) is str
                and re.fullmatch(r'[0-9a-f]{64}', reference['sha256']), 'PHASE_REFERENCE_INVALID')
    original = [{'check_id': c['check_id'], 'status': c['status']} for c in checks]
    observed = [{'check_id': c['check_id'], **fresh(c.get('observed_at_utc'), at,
                 min(manifest['max_age_seconds'], 180 if c['check_id'] == 'OSAKA_REPLICA_METADATA' else 300))}
                for c in checks]
    return {
        'schema': 'labbit.dr.recovery-readiness-report.v0.1-proposal', 'mode': 'OFFLINE_REVIEW',
        'readiness_status': 'BLOCKED', 'execution_gate': 'HOLD', 'recovery_authorized': False,
        'cloud_verified': False, 'run_id': plan['run_id'], 'plan_ref': plan['plan_ref'],
        'reviewed_at_utc': now_utc, 'source_reviewed_at_utc': report['reviewed_at_utc'],
        'source_report_freshness': fresh(report['reviewed_at_utc'], at, manifest['max_age_seconds']),
        'source_sha256': {'review_plan': sha(plan_raw), 'manifest': sha(manifest_raw), 'finalize': sha(finalize_raw)},
        'input_consistency': 'LOCAL_PINNED_HASH_AND_CONTEXT_ONLY_NOT_PROVIDER_PROVENANCE',
        'target_binding': 'MANIFEST_ONLY_NOT_INDEPENDENT_TARGET_ATTESTATION',
        'original_checks': original, 'observation_freshness': observed,
        'freshness_scope': 'FINALIZE_CLAIM_TIMESTAMPS_ONLY_NOT_RAW_CLOUDWATCH_METRIC_REVALIDATION',
        'preserved_failures': [deepcopy(c) for c in original if c['status'] == 'FAIL'],
        'remaining_not_verified': list(UNVERIFIED),
        'blocking_dependencies': [
            {'id': 'BACKEND_MUTATION_ADMISSION', 'status': 'NOT_IMPLEMENTED_PM_CONFIRMED', 'owner': 'Backend'},
            {'id': 'WORKER_CLAIM_DISPATCH_PAUSE', 'status': 'NOT_IMPLEMENTED_PM_CONFIRMED', 'owner': 'Backend'},
            {'id': 'GLOBAL_WRITER_FENCING_AND_WORK_RECONCILIATION', 'status': 'NOT_VERIFIED', 'owner': 'Infra_Data_Backend'},
            {'id': 'AUTHENTICATED_OPERATOR_APPROVAL', 'status': 'NOT_IMPLEMENTED', 'owner': 'Infra'},
            {'id': 'LIVE_RECOVERY_ADAPTERS', 'status': 'NOT_IMPLEMENTED', 'owner': 'Infra_Data_Delivery'},
            {'id': 'EXECUTION_WINDOW_AND_COST_APPROVAL', 'status': 'NOT_VERIFIED', 'owner': 'PM'},
        ],
        'modeled_stages': [{'step': s, 'implementation': 'SIMULATION_ONLY', 'live_execution_allowed': False} for s in model.STEPS],
        'real_operations': 0, 'slack_sends': 0,
        'limitations': ['No provider query, signature verification or full Evidence revalidation.',
                        'Stage2 scoped acceptance is not DR GO. This review neither creates nor advances a simulation.',
                        'Known FAIL is preserved even when its observation is expired; no automatic policy relaxation.'],
    }


def read_input(name):
    with Path(name).open('rb') as stream:
        return stream.read(MAX_BYTES + 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('plan', 'plan-sha256', 'manifest', 'finalize', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    try:
        result = inspect(read_input(args.plan), read_input(args.manifest), read_input(args.finalize),
                         args.plan_sha256, now_utc=datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'))
        with Path(args.output).open('xb') as stream:
            stream.write((json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n').encode())
        print(json.dumps({'mode': 'OFFLINE_REVIEW', 'readiness_status': 'BLOCKED', 'execution_gate': 'HOLD',
                          'recovery_authorized': False, 'report_written': True}))
        return 0  # Parsing/reporting succeeded; never a DR authorization exit code.
    except (InvalidHandoff, OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        code = str(error) if isinstance(error, InvalidHandoff) else 'LOCAL_HANDOFF_REVIEW_FAILED'
        print(json.dumps({'mode': 'OFFLINE_REVIEW', 'execution_gate': 'HOLD', 'recovery_authorized': False,
                          'cloud_verified': False, 'reason_code': code}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
