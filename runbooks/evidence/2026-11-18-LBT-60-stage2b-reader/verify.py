"""Offline comparison of submitted Reader evidence; never invokes AWS."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent


def verify(root=ROOT):
    checks = 0

    def check(condition, reason):
        nonlocal checks
        if not condition:
            raise ValueError(reason)
        checks += 1

    root = root.resolve()

    def confined_path(name):
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('bundle path outside bundle')
        return path

    def read(name):
        return json.loads(confined_path(name).read_bytes())

    manifest = read('manifest.json')
    names = [e['path'] for e in manifest['files']]
    check(len(names) == len(set(names)), 'duplicate manifest path')
    excluded = {'manifest.json', 'verification.json'}
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*')
              if p.is_file() and '__pycache__' not in p.relative_to(root).parts
              and p.relative_to(root).as_posix() not in excluded}
    check(set(names) == actual, 'manifest completeness')
    for entry in manifest['files']:
        path = confined_path(entry['path'])
        data = path.read_bytes()
        check(len(data) == entry['bytes'], 'artifact byte count: ' + entry['path'])
        check(hashlib.sha256(data).hexdigest() == entry['sha256'], 'artifact hash: ' + entry['path'])
    raw = confined_path('raw/LBT60_Stage2B_QA_Result.json').read_bytes()
    check(len(raw) == 3955, 'original result size')
    check(hashlib.sha256(raw).hexdigest() == '0501bac6ca3d48b49ae2559056eb0c9e4fef51d0ed708fe911e9c780f335e40e', 'original result bytes')
    result = json.loads(raw)
    check(result['readbackVerdict'] == 'PASS_SCOPED_READER_2_OF_2', 'Reader verdict')
    check(result['completeStage2bAccepted'] is False, 'whole Stage2B not accepted')
    check(result['drExecutionGate'] == 'HOLD' and result['recoveryAuthorized'] is False, 'DR safety')
    check(result['adminIdentityAccountVerified'] is True, 'reported identity')
    check(result['accountId'] == '299311846289' and result['region'] == 'ap-northeast-3', 'target')
    archive = read('historical/archive-manifest.json')
    synthetic = read('historical/synthetic-receipt.json')
    check({c['name'] for c in result['checks']} == {'archive', 'synthetic'} and len(result['checks']) == 2, 'exact Reader pair')
    for c in result['checks']:
        old = archive if c['name'] == 'archive' else synthetic
        binding = old['destination'] if c['name'] == 'archive' else old['binding']
        check((c['bucket'], c['key']) == (binding['bucket'], binding['key']), 'historical object')
        check(c['pinnedVersionId'] == c['observedVersionId'] == old['version_id'], 'pinned version')
        size = old['bytes'] if c['name'] == 'archive' else old['readback_bytes']
        digest = old['binding']['archive_sha256'] if c['name'] == 'archive' else old['readback_sha256']
        check(c['expectedSize'] == c['observedSize'] == size, 'object size')
        check(c['expectedSha256'] == c['observedSha256'] == digest, 'object hash')
        check(c['observedEncryption'] == 'AES256' and c['status'] == 'PASS_SCOPED', 'scoped encryption result')
        check(all(c[k] is True for k in ('roleIdMatched', 'versionMatched', 'sizeMatched', 'sha256Matched', 'aes256Matched')), 'reported match flags')
        role = c['expectedRoleArn'].split(':role/')[1]
        check(c['qaStsArn'].startswith('arn:aws:sts::299311846289:assumed-role/' + role + '/'), 'reported Reader identity')
    trace = read('traceability.json')
    check(trace['reader_request_ids'] == {'archive': None, 'synthetic': None}, 'Reader IDs remain unknown')
    check(trace['approval_original_url'] is None and trace['approved_window_utc'] is None, 'approval gap preserved')
    check(trace['approval_status'] == 'USER_REPORTED_NOT_AUTHENTICATED', 'reported approval only')
    check(trace['qa_report_is_original_approval'] is False and trace['historical_request_ids_are_reader_requests'] is False, 'no historical substitution')
    check(trace['completeStage2bAccepted'] is False and trace['cloud_verified'] is False, 'no broad acceptance')
    check(trace['execution_gate'] == 'HOLD' and trace['recovery_authorized'] is False, 'HOLD remains')
    check(trace['remaining_not_verified'] == archive['remaining_not_verified'] == synthetic['remaining_not_verified'], 'four gates unchanged')
    check(trace['replica_lag_policy'] == 'EXISTING_FAIL_UNCHANGED', 'existing FAIL unchanged')
    return checks


if __name__ == '__main__':
    print(json.dumps({'offline_checks_passed': verify(), 'aws_calls': 0}))
