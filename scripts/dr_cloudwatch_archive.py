#!/usr/bin/env python3
"""Bounded injected-reader rehearsal. CLI is synthetic-only; no AWS SDK/HTTP/upload."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from dr_storage_verify import Rejected, require, safe_path, strict_json, utc
from dr_storage_probe import UNVERIFIED

MAX_PAGE = 1_200_000
MAX_BYTES = 8_000_000
MAX_CALLS = 32
MAX_STREAMS = 20
GROUP = '/aws/lambda/labbit-dr-slack-trial-sender'


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf8')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_plan(plan):
    require(plan.get('schema') == 'labbit.dr.cloudwatch-archive-plan.v1', 'PLAN_SCHEMA')
    require(plan.get('account_id') == '299311846289' and plan.get('region') == 'ap-northeast-3'
            and plan.get('log_group') == GROUP, 'TARGET_MISMATCH')
    require(plan.get('execution_gate') == 'HOLD' and plan.get('execute_aws_read') is False
            and plan.get('execute_upload') is False and plan.get('recovery_authorized') is False,
            'PREPARATION_ONLY_REQUIRED')
    require(isinstance(plan.get('trial_id'), str) and bool(re.fullmatch(r'[a-z0-9-]{1,80}', plan['trial_id'])), 'TRIAL_INVALID')
    start, end = utc(plan.get('start_utc')), utc(plan.get('end_utc'))
    require(0 < (end - start).total_seconds() <= 3600, 'WINDOW_INVALID')
    ids = plan.get('expected_request_ids')
    require(isinstance(ids, list) and 0 < len(ids) <= 10 and len(set(ids)) == len(ids)
            and all(isinstance(x, str) and bool(re.fullmatch(r'[a-f0-9-]{36}', x)) for x in ids), 'REQUEST_IDS_INVALID')
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def token(value):
    require(isinstance(value, str) and 0 < len(value) <= 8192, 'TOKEN_INVALID')
    return value


def run(plan_raw, reader, clock=now):
    """reader(operation, params) returns exact caller-supplied JSON response bytes.

    Not an AWS wire/signature attestation. Core never creates a client or retries.
    Partial bytes survive ordinary exceptions in the returned bundle; process death
    before persistence is NOT covered. No live runner is provided.
    """
    plan = strict_json(plan_raw)
    start, end = validate_plan(plan)
    result = dict(schema='labbit.dr.cloudwatch-archive.v1', plan_sha256=digest(plan_raw),
                  plan_base64=base64.b64encode(plan_raw).decode(), pages=[],
                  observation_started_utc=clock(), observation_finished_utc=None,
                  status='NOT_VERIFIED', pagination='INCOMPLETE', reason_code='NOT_STARTED',
                  execution_gate='HOLD', recovery_authorized=False,
                  cloud_verified=False, remote_archive_verified=False, independent_qa_verified=False,
                  remaining_not_verified=UNVERIFIED,
                  representation='EXACT_CALLER_SUPPLIED_JSON_BYTES_NOT_AWS_WIRE_ATTESTATION',
                  expected_request_ids_seen=[], event_count=0, streams=[])
    used = 0
    seen_ids = set()

    def call(operation, params):
        nonlocal used
        require(len(result['pages']) < MAX_CALLS, 'CALL_LIMIT')
        require(used < MAX_BYTES, 'BYTE_LIMIT')
        began = clock()
        # Provider exceptions are intentionally not copied into reports.
        try:
            raw = reader(operation, dict(params))
        except Exception:
            raise Rejected('READER_OR_PARSE_FAILED') from None
        require(isinstance(raw, bytes), 'RESPONSE_BYTES_REQUIRED')
        require(0 < len(raw) <= MAX_PAGE and used + len(raw) <= MAX_BYTES, 'BYTE_LIMIT')
        finished = clock()
        require(utc(began) <= utc(finished), 'OBSERVATION_ORDER')
        used += len(raw)
        row = dict(operation=operation, parameters=params, started_utc=began, finished_utc=finished,
                   bytes=len(raw), sha256=digest(raw), response_base64=base64.b64encode(raw).decode())
        result['pages'].append(row)  # Even malformed bounded responses retained.
        response = strict_json(raw)
        metadata = response.get('ResponseMetadata')
        require(isinstance(metadata, dict) and metadata.get('HTTPStatusCode') == 200
                and isinstance(metadata.get('RequestId'), str) and 0 < len(metadata['RequestId']) <= 200,
                'RESPONSE_METADATA_INVALID')
        return response

    try:
        # Enumerate ALL names, not a date prefix: a warm Lambda stream may predate the trial.
        params = dict(logGroupName=GROUP, orderBy='LogStreamName', descending=False, limit=50)
        prior = set()
        while True:
            response = call('DescribeLogStreams', params)
            streams = response.get('logStreams')
            require(isinstance(streams, list) and len(streams) <= 50, 'STREAMS_INVALID')
            for item in streams:
                require(isinstance(item, dict), 'STREAMS_INVALID')
                name = item.get('logStreamName')
                require(isinstance(name, str) and 0 < len(name) <= 512
                        and ':' not in name and '*' not in name and name not in result['streams'], 'STREAM_NAME_INVALID')
                result['streams'].append(name)
                require(len(result['streams']) <= MAX_STREAMS, 'STREAM_LIMIT')
            nxt = response.get('nextToken')
            if nxt is None:
                break
            token(nxt)
            require(nxt not in prior, 'DESCRIBE_TOKEN_CYCLE')
            prior.add(nxt)
            params = dict(params, nextToken=nxt)
        for stream in result['streams']:
            params = dict(logGroupName=GROUP, logStreamName=stream, startTime=start, endTime=end,
                          startFromHead=True, unmask=False, limit=1000)
            prior = set()
            last_timestamp = -1
            while True:
                response = call('GetLogEvents', params)
                events = response.get('events')
                require(isinstance(events, list) and len(events) <= 1000, 'EVENTS_INVALID')
                for event in events:
                    require(isinstance(event, dict) and type(event.get('timestamp')) is int
                            and start <= event['timestamp'] < end and event['timestamp'] >= last_timestamp
                            and type(event.get('ingestionTime')) is int and event['ingestionTime'] >= 0
                            and isinstance(event.get('message'), str), 'EVENT_INVALID')
                    last_timestamp = event['timestamp']
                    result['event_count'] += 1  # Do not deduplicate identical messages/events.
                    for request_id in plan['expected_request_ids']:
                        if re.search(r'(?<![A-Za-z0-9-])' + re.escape(request_id) + r'(?![A-Za-z0-9-])', event['message']):
                            seen_ids.add(request_id)
                nxt = token(response.get('nextForwardToken'))
                if nxt == params.get('nextToken'):
                    break
                require(nxt not in prior, 'EVENT_TOKEN_CYCLE')
                prior.add(nxt)
                params = dict(params, nextToken=nxt)
        result['pagination'] = 'TERMINATED_FOR_OBSERVATION'
        result['reason_code'] = 'PAGINATION_ONLY_NOT_ARCHIVE_ACCEPTANCE'
    except Rejected as exc:
        result['reason_code'] = str(exc)
    except Exception:
        result['reason_code'] = 'READER_OR_PARSE_FAILED'
    result['expected_request_ids_seen'] = sorted(seen_ids)
    result['observation_finished_utc'] = clock()
    return result


def verify(raw, trusted_sha256, expected_plan_sha256):
    """Hash-bound offline protocol replay; no provider authenticity/completeness claim."""
    require(len(raw) <= MAX_BYTES * 2 and digest(raw) == trusted_sha256, 'ARCHIVE_HASH_MISMATCH')
    value = strict_json(raw)
    require(value.get('pagination') == 'TERMINATED_FOR_OBSERVATION', 'PARTIAL_CAPTURE_NOT_VERIFIABLE')
    plan_raw = base64.b64decode(value['plan_base64'], validate=True)
    require(digest(plan_raw) == expected_plan_sha256 == value.get('plan_sha256'), 'PLAN_HASH_MISMATCH')
    pages = value.get('pages')
    require(isinstance(pages, list) and len(pages) <= MAX_CALLS, 'PAGES_INVALID')
    times = [value['observation_started_utc']]
    for page in pages:
        times.extend([page['started_utc'], page['finished_utc']])
    times.append(value['observation_finished_utc'])
    require(all(utc(a) <= utc(b) for a, b in zip(times, times[1:])), 'OBSERVATION_ORDER')
    position = 0

    def replay(operation, params):
        nonlocal position
        require(position < len(pages), 'REPLAY_MISSING_RESPONSE')
        page = pages[position]
        position += 1
        require(page.get('operation') == operation and page.get('parameters') == params, 'REPLAY_REQUEST_MISMATCH')
        response = base64.b64decode(page['response_base64'], validate=True)
        require(len(response) == page.get('bytes') and digest(response) == page.get('sha256'), 'PAGE_HASH_MISMATCH')
        return response

    ticks = iter(times)
    computed = run(plan_raw, replay, lambda: next(ticks))
    require(position == len(pages), 'UNCONSUMED_RESPONSE')
    # Only terminated captures can be consistency-verified. Partial originals remain useful,
    # but are never silently promoted by guessing the missing failure/response.
    require(value == computed and value['pagination'] == 'TERMINATED_FOR_OBSERVATION', 'ARCHIVE_REPLAY_MISMATCH_OR_PARTIAL')
    return dict(status='PASS_SCOPED', scope='OFFLINE_BYTES_AND_PAGINATION_ONLY',
                archive_sha256=digest(raw), plan_sha256=expected_plan_sha256,
                execution_gate='HOLD', recovery_authorized=False, cloud_verified=False,
                remote_archive_verified=False, independent_qa_verified=False,
                remaining_not_verified=UNVERIFIED)


class MemoryLogs:
    """Synthetic two-page stream discovery and an empty intermediate event page."""
    def __init__(self, plan):
        self.plan = plan

    def __call__(self, operation, params):
        metadata = dict(HTTPStatusCode=200, RequestId='synthetic-request')
        if operation == 'DescribeLogStreams':
            body = dict(logStreams=[dict(logStreamName='synthetic-stream')], nextToken='list-1') if 'nextToken' not in params else dict(logStreams=[])
        elif 'nextToken' not in params:
            body = dict(events=[], nextForwardToken='events-1')
        else:
            start, _ = validate_plan(self.plan)
            events = [dict(timestamp=start + i, ingestionTime=start + 100,
                           message='SYNTHETIC START RequestId: ' + request_id)
                      for i, request_id in enumerate(self.plan['expected_request_ids'])]
            body = dict(events=events if params['nextToken'] == 'events-1' else [],
                        nextForwardToken='events-2')
        return encode(dict(body, ResponseMetadata=metadata))


def read_bounded(path, maximum):
    path = safe_path(path)
    require(path.is_file(), 'REGULAR_FILE_REQUIRED')
    with path.open('rb') as handle:
        raw = handle.read(maximum + 1)
    require(0 < len(raw) <= maximum, 'FILE_SIZE_INVALID')
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    simulate = sub.add_parser('simulate', help='Synthetic response bytes only; never reads AWS')
    simulate.add_argument('--plan', required=True)
    simulate.add_argument('--output', required=True)
    inspect = sub.add_parser('verify', help='Offline, externally hash-bound archive consistency')
    inspect.add_argument('--archive', required=True)
    inspect.add_argument('--sha256', required=True)
    inspect.add_argument('--plan-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'simulate':
            plan_raw = read_bounded(args.plan, 65536)
            plan = strict_json(plan_raw)
            result = run(plan_raw, MemoryLogs(plan))
            result_raw = encode(result)
            output = Path(args.output).absolute()
            safe_path(output.parent)
            # Exclusive creation: no overwrite, merge, automatic retry or resume.
            with output.open('xb') as handle:
                handle.write(result_raw)
            summary = verify(result_raw, digest(result_raw), digest(plan_raw))
            summary['mode'] = 'SYNTHETIC_ONLY'
        else:
            summary = verify(read_bounded(args.archive, MAX_BYTES * 2), args.sha256, args.plan_sha256)
        print(json.dumps(summary, sort_keys=True))
        return 0
    except Exception:
        print(json.dumps(dict(status='NOT_VERIFIED', reason_code='LOCAL_ARCHIVE_REJECTED',
                              execution_gate='HOLD', recovery_authorized=False)))
        return 2


if __name__ == '__main__':
    sys.exit(main())
