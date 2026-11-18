"""Offline evidence consistency checks. Never imports an AWS client or operational helper."""
import hashlib
import json
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parent
EXPECTED = {('backend', '/livez'), ('backend', '/readyz'), ('web', '/healthz')}
DIGESTS = {
    'backend': 'sha256:22499ba6514450c89aba5c041a8d5182f504780315e9ce78614b2d501b924651',
    'web': 'sha256:57c5f7e8a23981a05989781af0b4e74ad248497b56bbeb1f0a5fc8d5e2620477',
}


def confined_path(root, name):
    path, windows = PurePosixPath(name), PureWindowsPath(name)
    candidate = root / path
    if (path.is_absolute() or windows.drive or windows.is_absolute() or '..' in path.parts
            or '\\' in name or not candidate.resolve().is_relative_to(root.resolve())):
        raise ValueError('PATH_OUTSIDE_BUNDLE')
    return candidate


def load(root, path):
    return json.loads(confined_path(root, path).read_text(encoding='utf-8'))


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.utcoffset() is None:
        raise ValueError('Timezone required')
    return parsed


def validate(root=ROOT, integrity=True):
    try:
        return validate_contents(root, integrity)
    except (OSError, ValueError, KeyError, TypeError):
        return {'scope': 'OFFLINE_SUBMITTED_EVIDENCE_CONSISTENCY', 'passed': 0, 'total': 1,
                'state': 'FAIL', 'checks': [{'name': 'evidence_path_schema_or_read_error', 'pass': False}]}


def validate_contents(root, integrity):
    checks = []

    def check(name, condition):
        checks.append({'name': name, 'pass': bool(condition)})

    if integrity:
        manifest = load(root, 'manifest.json')
        names = [r['file'] for r in manifest['files']]
        check('manifest_unique', len(names) == len(set(names)))
        actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()
                  and '__pycache__' not in p.parts and p.name not in {'manifest.json', 'verification.json'}}
        check('manifest_complete', set(names) == actual)
        for row in manifest['files']:
            try:
                candidate = confined_path(root, row['file'])
                safe = True
            except ValueError:
                safe = False
            check('safe_path:' + row['file'], safe)
            if not safe:
                continue
            raw = candidate.read_bytes()
            check('sha_size:' + row['file'], len(raw) == row['bytes'] and
                  hashlib.sha256(raw).hexdigest() == row['sha256'])

    observation = load(root, 'http/latest-observation.json')
    result = load(root, 'http/http-recheck.json')
    pods = observation['pods']
    check('two_pods', len(pods) == 2 and {p['role'] for p in pods} == {'backend', 'web'}
          and len({p['uid'] for p in pods}) == 2)
    by_role = {p['role']: p for p in pods}
    for role, pod in by_role.items():
        check('ready:' + role, pod['ready'] is True and pod['phase'] == 'Running')
        app = [c for c in pod['containers'] if c['name'] == 'common-app']
        check('digest:' + role, len(app) == 1 and app[0]['imageID'] ==
              'ghcr.io/ktcloud4-sl/' + role + '@' + DIGESTS[role])
    for kind in ['portforward', 'podproxy']:
        rows = result[kind]
        check('three_paths:' + kind, len(rows) == 3 and {(r['role'], r['path']) for r in rows} == EXPECTED)
        for row in rows:
            key = kind + ':' + row['role'] + ':' + row['path']
            check('pod_uid:' + key, row['role'] in by_role and row['pod_uid'] == by_role[row['role']]['uid'])
            check('time:' + key, timestamp(result['started_at_utc']) <= timestamp(row['request_at_utc'])
                  <= timestamp(row['completed_at_utc']) <= timestamp(result['completed_at_utc']))
            if kind == 'portforward':
                check('health:' + key, row.get('http_status') == 200 and row['state'] == 'OBSERVED'
                      and row.get('pod_uid_verified_after') is True and row.get('body_bytes') == 3)
            else:
                check('timeout_preserved:' + key, row['state'] == 'NOT_VERIFIED'
                      and row['reason_code'] == 'TRANSPORT_TIMEOUT')
    check('tunnel_cleanup', result['tunnels_terminated'] is True and result['ports_closed'] is True)
    check('target_binding', result['target_endpoint_verified'] is True and result['cluster_ca_verified'] is True)
    check('limited_http_pass', result['state'] == 'PASS_SCOPED')
    cleanup = load(root, 'http/cleanup.json')
    check('app_cleanup', cleanup['restored_app_absence'] is True and not cleanup['remaining_resources']
          and not cleanup['remaining_pod_names'])
    expected = {(r['kind'], r['name'], r['uid']) for r in observation['resources']}
    expected.update(('Application', r['name'], r['uid']) for r in observation['apps'])
    deleted = [(r['kind'], r['name'], r['uid']) for r in cleanup['deleted']]
    check('exact_owned_deletes', len(deleted) == 9 and len(set(deleted)) == 9 and set(deleted) == expected)
    registration = load(root, 'http/credential-registration.json')
    credential_cleanup = load(root, 'http/credential-cleanup.json')
    registered = {(r['namespace'], r['name'], r['uid']) for r in registration['created']}
    removed = {(r['namespace'], r['name'], r['uid']) for r in credential_cleanup['entries'] if r['state'] == 'DELETED'}
    check('exact_credential_deletes', credential_cleanup['state'] == 'DELETED_VERIFIED'
          and len(registered) == 2 and registered == removed)
    baseline = load(root, 'http/baseline.json')
    final = load(root, 'http/post-cleanup-baseline.json')
    check('restored_baseline', all(final[k] is True for k in
          ['applications_absent', 'app_resources_absent', 'external_routes_absent', 'shared_spc_uid_unchanged'])
          and final['namespace_uid'] == baseline['namespace_uid']
          and final['image_pull_secret_metadata_present'] is False
          and not final['argo_repository_credential_secret_names'])
    check('cleanup_after_http', timestamp(result['completed_at_utc']) < timestamp(cleanup['started_at_utc'])
          < timestamp(final['observed_at_utc']))
    sql = load(root, 'replica/source-sql-20261118T065124Z.json')
    check('two_sql_snapshots', len(sql['snapshots']) == 2 and sql['status'] == 'READ_ONLY_SQL_COLLECTED')
    for i, snap in enumerate(sql['snapshots']):
        check('sql_readonly:' + str(i), snap['read_only'] == 'on' and snap['archive_timeout'] == '5min')
        check('lsn_gaps:' + str(i), len(snap['replicas']) == 1 and snap['replicas'][0]['state'] == 'streaming'
              and all(snap['replicas'][0][k] == 0 for k in ['source_flush_to_sent_bytes',
                      'sent_to_write_bytes', 'write_to_flush_bytes', 'flush_to_replay_bytes']))
    check('null_not_zero', sql['snapshots'][1]['replicas'][0]['replay_lag_seconds'] is None)
    check('sql_cleanup', sql['session_terminated'] is True and sql['port_closed'] is True)
    safety = load(root, 'safety.json')
    check('run_identity', result['run_id'] == safety['run_id'] == 'osaka-http-trial-20261118-02')
    check('hold', safety['execution_gate'] == 'HOLD' and safety['recovery_authorized'] is False
          and safety['cloud_verified'] is False)
    check('four_not_verified', safety['four_required_checks'] == {k: 'NOT_VERIFIED' for k in
          ['REQUIRED_SETTINGS', 'RUNTIME_PROVENANCE', 'SERVICE_FUNCTIONS', 'SINGLE_WRITER']})
    check('old_fail_preserved', safety['original_phase_fail_preserved'] is True
          and safety['original_phase_lag_seconds'] == [101, 221, 41]
          and safety['original_phase_artifacts_modified'] is False)
    return {'scope': 'OFFLINE_SUBMITTED_EVIDENCE_CONSISTENCY', 'checks': checks,
            'passed': sum(c['pass'] for c in checks), 'total': len(checks),
            'state': 'PASS' if checks and all(c['pass'] for c in checks) else 'FAIL'}


if __name__ == '__main__':
    report = validate()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['state'] == 'PASS' else 1)
