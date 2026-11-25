"""Read-only offline verification of this decision record and its prior PR bytes."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent


def verify():
    repo = ROOT.parents[2]
    count = 0

    def check(ok, reason):
        nonlocal count
        if not ok:
            raise ValueError(reason)
        count += 1

    def confined(root, name):
        candidate = (root / name).resolve()
        check(candidate.is_relative_to(root.resolve()), 'path escapes root: ' + name)
        return candidate

    def load(name):
        return json.loads(confined(ROOT, name).read_bytes())

    manifest = load('manifest.json')
    entries = manifest['files']
    names = [e['path'] for e in entries]
    check(len(names) == len(set(names)), 'duplicate manifest entry')
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*')
              if p.is_file() and '__pycache__' not in p.relative_to(ROOT).parts
              and p.relative_to(ROOT).as_posix() not in {'manifest.json', 'validation.json'}}
    check(set(names) == actual, 'manifest coverage')
    for item in entries:
        raw = confined(ROOT, item['path']).read_bytes()
        check(len(raw) == item['bytes'], 'size mismatch: ' + item['path'])
        check(hashlib.sha256(raw).hexdigest() == item['sha256'], 'SHA mismatch: ' + item['path'])

    inventory = load('inventory.json')
    for item in inventory['unchanged_prior_pr_files']:
        raw = confined(repo, item['path']).read_bytes()
        if item['byte_comparison'] == 'CRLF_TO_LF_TEXT':
            raw = raw.replace(b'\r\n', b'\n')
        check(hashlib.sha256(raw).hexdigest() == item['sha256'], 'prior PR artifact changed: ' + item['path'])
    for item in inventory['current_increment_files']:
        if item['path'].startswith('runbooks/operations/') or item['path'] == '.gitattributes':
            raw = confined(repo, item['path']).read_bytes()
            check(hashlib.sha256(raw).hexdigest() == item['sha256'], 'current pointer changed: ' + item['path'])

    state = load('acceptance-status.json')
    source = load('sources/jira-11241.json')
    body = source['body']
    check(source['id'] == '11241' and source['updated'] == '2026-11-19T09:38:41.492+0900', 'latest decision identity')
    for phrase in ['ACCEPTED_SCOPED', 'completeStage2bAccepted=false', '별도로 요구하지 않는다',
                   'USD5', 'USD1', 'USD4', 'NOT_RETAINED', '사후·범위 한정 예외 수용']:
        check(phrase in body, 'missing owning decision: ' + phrase)
    check(state['stage2_agreed_limited_test_and_evidence_qa'] == 'ACCEPTED_SCOPED', 'scoped acceptance')
    check(state['stage2b']['completeStage2bAccepted'] is False, 'full stage2b must stay false')
    check(state['stage2b']['owner_delegation']['request_further_pm_original'] is False, 'no renewed PM original gate')
    exception = state['stage2b']['historical_reader_exception']
    check(exception['reader_s3_request_ids'] == [None, None], 'do not invent RequestIds')
    check(exception['original_approval_link'] is None and exception['exact_approved_work_window_utc'] is None, 'do not invent old approval')
    check(exception['request_aws_requery'] is False and exception['actual_execution_time_is_approval_window_evidence'] is False, 'no replacement proof')
    budget = state['budget']
    check(budget['combined_management_target'] == 5 and budget['stage2a_retained_8_resources_target'] == 1
          and budget['stage2b_dedicated_resources_target'] == 4, 'new same-period budget allocation')
    check(budget['retroactive_20261113_plan_allocation'] is False and budget['hard_billing_cap'] is False
          and budget['actual_cost_attribution'] == 'NOT_VERIFIED', 'budget scope cannot be promoted')
    check(budget['exact_period_start_utc'] is None and budget['exact_period_end_utc'] is None, 'no invented cost UTC window')
    for field in ['archive_minimum_until_utc', 'synthetic_minimum_until_utc']:
        check(state['retention'][field] in body, 'retention must match source: ' + field)
    retention = state['retention']
    check(retention['review_interval_days'] == 7 and retention['qa_incomplete_keep'] is True
          and retention['automatic_delete'] is False and retention['expiry_is_disposal_approval'] is False, 'manual retention safety')
    safety = state['safety']
    check(safety['required_gates'] == dict.fromkeys(['REQUIRED_SETTINGS', 'RUNTIME_PROVENANCE', 'SERVICE_FUNCTIONS', 'SINGLE_WRITER'], 'NOT_VERIFIED'), 'four unverified gates')
    check(safety['replica_policy_result'] == 'FAIL' and safety['execution_gate'] == 'HOLD'
          and safety['recovery_authorized'] is False and safety['cloud_verified'] is False, 'DR safety must not be promoted')
    check(state['stage2c']['replica_lag_phase_seconds'] == [101, 221, 41]
          and state['stage2c']['replica_lag_policy_seconds'] == 15, 'observed policy failure preserved')
    check(all(value == 0 for value in state['actions_this_update'].values()), 'no live action attestation')
    for number, stage in [('11234', 'stage2a'), ('11235', 'stage2c'), ('11236', 'stage2c')]:
        comment = load('sources/jira-' + number + '.json')
        check(comment['id'] == number and 'SCOPED' in comment['body'], 'source-scoped QA: ' + number)
        check(state[stage]['status'] == 'ACCEPTED_SCOPED', 'stage acceptance boundary: ' + stage)
    for item in inventory['current_increment_files']:
        if item['path'].startswith('runbooks/operations/'):
            check('2026-11-19-LBT-60-stage2-scoped-acceptance/README.md' in confined(repo, item['path']).read_text(encoding='utf-8'), 'current decision pointer: ' + item['path'])
    return {'result': 'PASS_OFFLINE_DOCUMENT_AND_BYTE_CONSISTENCY', 'checks': count,
            'prior_pr_files_verified_unchanged': len(inventory['unchanged_prior_pr_files']),
            'aws_calls': 0, 'slack_sends': 0, 'new_runtime_or_cloud_validation': False}


if __name__ == '__main__':
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
