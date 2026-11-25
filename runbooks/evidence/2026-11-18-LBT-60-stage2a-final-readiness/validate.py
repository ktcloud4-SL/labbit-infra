"""Offline checks of submitted evidence; no AWS SDK, network or mutations."""
from pathlib import Path
from decimal import Decimal
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
checks = []


def load(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    checks.append(name)


def main():
    check('IDENTITY_ACCOUNT_ADMIN3', load('raw/identity.json')['response']['Arn'] == 'arn:aws:iam::299311846289:user/admin3')
    plan = load('raw/plan-summary.json')
    state = load('raw/state-pinned-summary.json')
    check('PLAN_EIGHT_NO_OP', len(plan['resource_changes']) == 8 and all(x['actions'] == ['no-op'] for x in plan['resource_changes']))
    check('PLAN_STATE_ADDRESSES_IDENTICAL', sorted(x['address'] for x in plan['resource_changes']) == state['managed_addresses'])
    check('NO_SENDER_RESOURCE', not any('.sender[' in x['address'] for x in plan['resource_changes']))
    check('NO_RESOURCE_MUTATIONS', plan['resource_action_count'] == {'create': 0, 'update': 0, 'delete': 0, 'no-op': 8, 'read': 0})
    check('OUTPUT_ONLY_EXIT_TWO', plan['plan_exit_code'] == 2 and plan['output_changes']['trial_resources']['actions'] == ['update'])
    check('OUTPUT_SENDER_DISABLED', plan['output_changes']['trial_resources']['after']['lambda_name'] is None and plan['output_changes']['trial_resources']['after']['sender_provisioned'] is False)
    check('PLAN_COMPLETE_NOT_ERRORED', plan['complete'] is True and plan['errored'] is False)
    check('PLAN_SOURCE_SHA_MATCH', plan['source_main_sha256'] == load('raw/source.json')['main_tf_sha256'])
    check('PLAN_LOG_HASH', hashlib.sha256((ROOT / 'raw/plan.log').read_bytes()).hexdigest() == load('raw/plan-receipt.json')['sha256'])
    heads = [load('raw/' + x + '.json')['response'] for x in ['state-head-before', 'state-head-after', 'state-head-final']]
    check('STATE_VERSION_STABLE', all(x['VersionId'] == state['requested_version'] == state['returned_version'] for x in heads))
    check('STATE_HEAD_IDENTICAL', all(all(x[k] == heads[0][k] for k in ['ETag', 'ContentLength', 'LastModified']) for x in heads))
    check('PINNED_LINEAGE_SERIAL', state['lineage'] == 'ea5d14ba-c37e-b2f4-a681-6c7304acb08d' and state['serial'] == 6 and state['raw_state_saved'] is False)
    check('NO_LOCK_CREATED', all(load('raw/' + x + '.json')['explicit_absence'] is True for x in ['lock-before', 'lock-after']))
    check('SECRET_NOT_SCHEDULED', 'DeletedDate' not in load('raw/secret-metadata.json')['response'])
    groups = load('raw/log-metadata.json')['response']['logGroups']
    check('EXACT_LOG_GROUP_30_DAYS', len(groups) == 1 and groups[0]['logGroupName'] == '/aws/lambda/labbit-dr-slack-trial-sender' and groups[0]['retentionInDays'] == 30)
    tags = load('raw/cost-tags.json')['response']['CostAllocationTags']
    check('COST_TAGS_INACTIVE', {x['TagKey']: x['Status'] for x in tags} == {'Purpose': 'Inactive', 'Jira': 'Inactive'})
    usage = load('raw/cost-usage.json')
    check('CE_NO_REMAINING_PAGE', not usage['response'].get('NextPageToken') and not load('raw/cost-services.json')['response'].get('NextPageToken'))
    totals = {}
    for row in usage['response']['ResultsByTime']:
        for group in row['Groups']:
            key = group['Keys'][0]
            totals[key] = totals.get(key, Decimal(0)) + Decimal(group['Metrics']['UnblendedCost']['Amount'])
    cost = load('cost-summary.json')
    check('COST_SUMS_FROM_RECEIPTS', {k: str(v) for k, v in totals.items()} == cost['services_usd'] and str(sum(totals.values())) == cost['selected_services_total_usd'])
    check('COST_UNATTRIBUTED_NOT_FINAL', cost['stage2a_actual_cost_status'] == 'NOT_VERIFIED' and cost['estimated'] is True and cost['end_exclusive'] is True)
    decision = load('retention-decision.json')
    check('QA_NAME_MATCHES_JIRA_11231', decision['qa'] == '박희철' and decision['owner'] == '백서빈')
    check('NO_DISPOSAL_OR_DR_AUTHORIZATION', decision['aws_apply'] is False and decision['aws_mutation'] is False and decision['slack_send'] is False and decision['execution_gate'] == 'HOLD' and decision['recovery_authorized'] is False)
    check('FOUR_NOT_VERIFIED', len(decision['not_verified']) == 4 and decision['stage2a06'] == 'BLOCKED_PENDING_FINAL_QA')
    app = load('slack-app-observation.json')
    check('APP_COLLABORATOR_NOT_INFERRED', app['app_id'] == 'A0CGY10UD7G' and app['collaborator_slack_user_id'] == 'U0BQPTGG44X' and app['individual_webhook_revoke_verified'] is False and app['app_or_webhook_changes_performed'] is False)
    for entry in load('manifest.json')['files']:
        path = ROOT / entry['path']
        raw = path.read_bytes()
        check('MANIFEST:' + entry['path'], len(raw) == entry['bytes'] and hashlib.sha256(raw).hexdigest() == entry['sha256'])
        check('SECRET_SCAN:' + entry['path'], not re.search(rb'https://hooks[.]slack[.]com/services/[A-Za-z0-9]|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----', raw))
    print(json.dumps(dict(status='PASS', assertions=len(checks), scope='OFFLINE_SUBMITTED_EVIDENCE_INTEGRITY_ONLY', checks=checks), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
