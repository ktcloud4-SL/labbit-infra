"""Explicitly invoked CloudWatch read collector; no live CLI/default credentials.

SDK responses are canonical derived JSON, not original AWS HTTP wire bytes.
All live entry points require a separate reviewed request, CurrentUser DPAPI
store and explicit temporary credentials. No S3/Slack/mutation integration.
"""
import base64
from copy import deepcopy
from datetime import datetime, timezone
import os
import re
from urllib.parse import urlsplit

import dr_cloudwatch_archive as core
from dr_archive_journal import Journal, WindowsProtection
from dr_storage_verify import require, strict_json, utc
from dr_storage_transport import SendGate

REGION = 'ap-northeast-3'
ACCOUNT = '299311846289'
SDK_VERSION = '1.43.127'


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_request(scope_raw, request_raw, *, live):
    require(len(scope_raw) <= 65536 and len(request_raw) <= 65536, 'INPUT_SIZE')
    scope, request = strict_json(scope_raw), strict_json(request_raw)
    core.validate_plan(scope)
    require(request.get('schema') == 'labbit.dr.cloudwatch-collector-request.v1', 'COLLECTOR_REQUEST_SCHEMA')
    require(request.get('scope_sha256') == core.digest(scope_raw), 'SCOPE_HASH_MISMATCH')
    require(request.get('execution_gate') == 'HOLD' and request.get('recovery_authorized') is False
            and request.get('execute_upload') is False and request.get('execute_delete') is False, 'SAFETY_GATE')
    require(request.get('execute_aws_read') is live and request.get('mode') == ('APPROVED_READ' if live else 'SYNTHETIC'), 'EXPLICIT_MODE_REQUIRED')
    collection = request.get('collection_id')
    require(isinstance(collection, str) and bool(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', collection)), 'COLLECTION_ID')
    require(request.get('collector_role_arn') == f'arn:aws:iam::{ACCOUNT}:role/labbit-dr-archive-{collection}-collector', 'COLLECTOR_ROLE')
    require(isinstance(request.get('collector_role_id'), str) and bool(re.fullmatch(r'AROA[A-Z0-9]{16,32}', request['collector_role_id'])), 'COLLECTOR_ROLE_ID')
    for key in ('read_approval_reference', 'local_storage_approval_reference', 'non_seoul_path_reference'):
        value = request.get(key)
        require(isinstance(value, str) and 0 < len(value.strip()) <= 256, 'APPROVAL_REFERENCE_REQUIRED')
    start, end = utc(request.get('work_start_utc')), utc(request.get('work_end_utc'))
    require(0 < (end-start).total_seconds() <= 3600, 'WORK_WINDOW')
    require(type(request.get('max_resume_age_seconds')) is int and 1 <= request['max_resume_age_seconds'] <= 3600, 'RESUME_AGE')
    return scope, request


class SDKReader:
    """Caller-owned explicit SDK clients, built by build_reader below."""
    representation = 'SDK_PARSED_RESPONSE_CANONICAL_JSON_NOT_HTTP_WIRE'

    def __init__(self, sts, logs, gates, scope, request):
        self.sts, self.logs, self.gates = sts, logs, gates
        self.start, self.end = core.validate_plan(scope)
        self.request, self.identity_ok = request, False
        self.closed = False

    def identity(self):
        require(not self.closed, 'COLLECTOR_CLOSED')
        self.identity_ok = False
        try:
            response = self.gates['sts'].call('POST', self.sts.get_caller_identity)
            check_identity(response, self.request)
        except Exception:
            raise ValueError('IDENTITY_QUERY_NOT_CONFIRMED') from None
        self.identity_ok = True
        return response

    def __call__(self, operation, parameters):
        require(not self.closed and operation in ('DescribeLogStreams', 'GetLogEvents'), 'READ_OPERATION_REQUIRED')
        require(parameters.get('logGroupName') == core.GROUP, 'LOG_GROUP_MISMATCH')
        common = {'logGroupName'} | ({'nextToken'} if 'nextToken' in parameters else set())
        if 'nextToken' in parameters: core.token(parameters['nextToken'])
        if operation == 'GetLogEvents':
            stream = parameters.get('logStreamName')
            require(set(parameters) == common | {'logStreamName', 'startTime', 'endTime', 'startFromHead', 'unmask', 'limit'}
                    and parameters.get('unmask') is False and parameters.get('startFromHead') is True
                    and type(parameters.get('startTime')) is int and parameters['startTime'] == self.start
                    and type(parameters.get('endTime')) is int and parameters['endTime'] == self.end
                    and type(parameters.get('limit')) is int and parameters['limit'] == 1000
                    and isinstance(stream, str) and 0 < len(stream) <= 512 and ':' not in stream and '*' not in stream,
                    'MASKED_BOUNDED_READ_REQUIRED')
        else:
            require(set(parameters) == common | {'orderBy', 'descending', 'limit'}
                    and parameters.get('orderBy') == 'LogStreamName' and parameters.get('descending') is False
                    and type(parameters.get('limit')) is int and parameters['limit'] == 50, 'FULL_DISCOVERY_REQUIRED')
        require(self.identity_ok, 'IDENTITY_GATE_CLOSED')
        method = self.logs.describe_log_streams if operation == 'DescribeLogStreams' else self.logs.get_log_events
        try:
            return core.encode(self.gates['logs'].call('POST', lambda: method(**parameters)))
        except Exception:
            raise ValueError('LOG_QUERY_FAILED') from None

    def close(self):
        self.closed = True
        failed = False
        for client in (self.logs, self.sts):
            try: client.close()
            except Exception: failed = True
        return dict(closed=True, client_close_failed=failed)


def wire_guard(service, request, **_):
    url = urlsplit(request.url)
    require(request.method == 'POST' and url.scheme == 'https' and url.hostname == f'{service}.{REGION}.amazonaws.com'
            and url.port in (None, 443) and not url.query and not url.fragment and not url.username and not url.password
            and url.path in ('', '/'), 'SDK_ENDPOINT_BLOCKED')
    if service == 'logs':
        target = request.headers.get('X-Amz-Target', request.headers.get('x-amz-target'))
        if isinstance(target, bytes): target = target.decode('ascii')
        require(target in ('Logs_20140328.DescribeLogStreams', 'Logs_20140328.GetLogEvents'), 'SDK_OPERATION_BLOCKED')


def build_reader(scope_raw, request_raw, credentials):
    """Construct guarded clients only. No SDK call/AssumeRole/credential refresh.

    This function does NOT authenticate approval strings. A human-reviewed caller
    must supply authorized inputs and exact temporary role credentials separately.
    """
    scope, request = validate_request(scope_raw, request_raw, live=True)
    require(isinstance(credentials, dict) and set(credentials) == {'access_key_id', 'secret_access_key', 'session_token'}
            and all(isinstance(v, str) and 1 <= len(v) <= 16384 and not any(c.isspace() for c in v) for v in credentials.values()), 'EXPLICIT_TEMPORARY_CREDENTIALS_REQUIRED')
    clients, gates = {}, {}
    try:
        import botocore
        from botocore.config import Config
        from botocore.session import Session
        require(botocore.__version__ == SDK_VERSION, 'PINNED_SDK_REQUIRED')
        session = Session()
        session.get_component('config_store').set_config_variable('profile', None)
        for key, value in dict(config_file=os.devnull, credentials_file=os.devnull, region=REGION).items():
            session.set_config_variable(key, value)
        session.set_credentials(credentials['access_key_id'], credentials['secret_access_key'], credentials['session_token'])
        config = Config(region_name=REGION, signature_version='v4', defaults_mode='standard', connect_timeout=3, read_timeout=5,
                        retries={'mode': 'standard', 'total_max_attempts': 1}, proxies={}, ignore_configured_endpoint_urls=True,
                        use_fips_endpoint=False, use_dualstack_endpoint=False)
        for service in ('sts', 'logs'):
            clients[service] = session.create_client(service, region_name=REGION, use_ssl=True, verify=True,
                endpoint_url=f'https://{service}.{REGION}.amazonaws.com', config=config)
            gates[service] = SendGate(lambda request, _service=service, **kwargs: wire_guard(_service, request, **kwargs))
            clients[service].meta.events.register_first(f'before-send.{service}.*', gates[service].check)
        return SDKReader(clients['sts'], clients['logs'], gates, scope, request)
    except Exception:
        for client in clients.values():
            try: client.close()
            except Exception: pass
        raise ValueError('SDK_SETUP_BLOCKED') from None


def check_identity(response, request):
    require(isinstance(response, dict), 'IDENTITY_RESPONSE')
    meta = response.get('ResponseMetadata', {})
    require(type(meta.get('HTTPStatusCode')) is int and meta['HTTPStatusCode'] == 200
            and isinstance(meta.get('RequestId'), str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{1,128}', meta['RequestId'])), 'IDENTITY_METADATA')
    role = request['collector_role_arn'].rsplit('/', 1)[1]
    match = re.fullmatch(rf'arn:aws:sts::{ACCOUNT}:assumed-role/{re.escape(role)}/([A-Za-z0-9_+=,.@-]{{2,64}})', response.get('Arn', ''))
    require(response.get('Account') == ACCOUNT and match is not None
            and response.get('UserId') == request['collector_role_id'] + ':' + match[1], 'IDENTITY_MISMATCH')
    return dict(account=ACCOUNT, arn=response['Arn'], user_id=response['UserId'], request_id=meta['RequestId'])


def collect(scope_raw, request_raw, journal, reader, *, live=False, clock=now, fault=lambda *_: None):
    """Resume by replaying committed pages, then fetch only the next missing page.

    Caller owns/closes reader and Journal. BaseException fault hooks are for process
    interruption tests; normal provider/storage failures return no raw error body.
    """
    _, request = validate_request(scope_raw, request_raw, live=live)
    binding = core.digest(scope_raw + b'\0' + request_raw)
    require(journal.context.endswith(binding.encode('ascii')), 'JOURNAL_BINDING')
    stamp = clock()
    def current():
        t = clock()
        require(utc(request['work_start_utc']) <= utc(t) < utc(request['work_end_utc']), 'WORK_WINDOW_CLOSED')
        return t
    current()
    if not journal.rows:
        journal.append('HEADER', dict(binding=binding, started_utc=stamp, representation=reader.representation))
    header = journal.rows[0]
    require(header['kind'] == 'HEADER' and header['value']['binding'] == binding
            and header['value']['representation'] == reader.representation, 'HEADER_MISMATCH')
    require(0 <= (utc(stamp)-utc(header['value']['started_utc'])).total_seconds() <= request['max_resume_age_seconds'], 'RESUME_EXPIRED')
    pages, pending, identities, final = [], None, 0, None
    for row in journal.rows[1:]:
        kind, value = row['kind'], row['value']
        require(final is None, 'AFTER_FINAL')
        if kind in ('IDENTITY_INTENT', 'INTENT'):
            require(pending is None, 'UNFINISHED_ATTEMPT')
            pending = row
            if kind == 'IDENTITY_INTENT': identities += 1
        elif kind in ('IDENTITY', 'PAGE'):
            require(pending is not None and value['intent_seq'] == pending['seq']
                    and pending['kind'] == ('IDENTITY_INTENT' if kind == 'IDENTITY' else 'INTENT'), 'ATTEMPT_CHAIN')
            if kind == 'PAGE':
                raw = base64.b64decode(value['response_base64'], validate=True)
                require(len(raw) == value['bytes'] and core.digest(raw) == value['sha256'], 'PAGE_HASH')
                pages.append(dict(pending['value'], **value))
            pending = None
        elif kind == 'FINAL':
            require(pending is None, 'UNFINISHED_ATTEMPT')
            final = value
        else:
            raise ValueError('JOURNAL_STATE_INVALID')
    require(pending is None, 'UNKNOWN_ATTEMPT_REQUIRES_REVIEW')
    require(len(pages) <= core.MAX_CALLS and sum(p['bytes'] for p in pages) <= core.MAX_BYTES, 'CAPTURE_LIMIT')
    observed = [header['value']['started_utc']]
    for page in pages: observed.extend([page['started_utc'], page['finished_utc']])
    require(all(utc(a) <= utc(b) for a, b in zip(observed, observed[1:])), 'OBSERVATION_ORDER')
    # Rebuild protocol state BEFORE STS or new log calls; cached corruption cannot
    # trigger even an identity request. Stop precisely at the cache boundary.
    class Boundary(BaseException): pass
    position = 0
    finish = None
    first_clock = True
    last_began = None
    def replay_clock():
        nonlocal finish, first_clock, last_began
        if first_clock:
            first_clock = False
            return header['value']['started_utc']
        if finish is not None:
            value, finish = finish, None
            return value
        if position < len(pages): return pages[position]['started_utc']
        last_began = final['finished_utc'] if final is not None else current()
        return last_began
    def cached(operation, parameters):
        nonlocal position, finish
        if position == len(pages): raise Boundary()
        page = pages[position]
        require(page['operation'] == operation and page['parameters'] == parameters, 'PAGE_REQUEST_MISMATCH')
        position += 1; finish = page['finished_utc']
        return base64.b64decode(page['response_base64'], validate=True)
    try:
        result = core.run(scope_raw, cached, replay_clock)
    except Boundary:
        result = None
    if result is not None:
        require(position == len(pages) and result['pagination'] == 'TERMINATED_FOR_OBSERVATION', 'CACHED_CAPTURE_INVALID')
        core.verify(core.encode(result), core.digest(core.encode(result)), core.digest(scope_raw))
    require(result is None or final is not None or position == len(pages), 'CAPTURE_STATE')
    if final is not None:
        require(result is not None and core.digest(core.encode(result)) == final['archive_sha256'], 'FINAL_HASH')
        return dict(archive=result, receipt=receipt(result, request, journal, identities, 0))
    # If crash occurred after the last committed response, finalization needs no AWS.
    if result is not None:
        journal.append('FINAL', dict(finished_utc=result['observation_finished_utc'], archive_sha256=core.digest(core.encode(result))))
        return dict(archive=result, receipt=receipt(result, request, journal, identities, 0))
    require(identities < 8, 'IDENTITY_ATTEMPT_LIMIT')
    began = current()
    require(utc(began) >= utc(observed[-1]), 'OBSERVATION_ORDER')
    intent = journal.append('IDENTITY_INTENT', dict(started_utc=began))
    fault('after_identity_intent')
    try:
        identity = check_identity(reader.identity(), request)
    except Exception:
        raise ValueError('IDENTITY_NOT_CONFIRMED_ATTEMPT_PRESERVED') from None
    journal.append('IDENTITY', dict(intent_seq=intent['seq'], identity=identity, finished_utc=current()))
    # Run the same validated protocol again, replay cache with original observation
    # times and persist every fresh response before returning it to the core.
    position, finish, first_clock, new_calls = 0, None, True, 0
    def durable(operation, parameters):
        nonlocal position, finish, new_calls
        if position < len(pages): return cached(operation, parameters)
        require(len(pages)+new_calls < core.MAX_CALLS, 'CALL_LIMIT')
        current()
        began = last_began
        require(began is not None, 'CALL_CLOCK_REQUIRED')
        intent = journal.append('INTENT', dict(operation=operation, parameters=deepcopy(parameters), started_utc=began))
        fault('after_intent')
        try: raw = reader(operation, parameters)
        except Exception: raise ValueError('LOG_READ_FAILED_ATTEMPT_PRESERVED') from None
        fault('after_response')
        require(type(raw) is bytes and 0 < len(raw) <= core.MAX_PAGE
                and sum(p['bytes'] for p in pages)+getattr(durable, 'bytes', 0)+len(raw) <= core.MAX_BYTES, 'RESPONSE_LIMIT_ATTEMPT_PRESERVED')
        finish = current()
        journal.append('PAGE', dict(intent_seq=intent['seq'], response_base64=base64.b64encode(raw).decode(),
                                   bytes=len(raw), sha256=core.digest(raw), finished_utc=finish))
        new_calls += 1; durable.bytes = getattr(durable, 'bytes', 0)+len(raw)
        fault('after_page')
        return raw
    result = core.run(scope_raw, durable, replay_clock)
    # Never promote malformed/partial/unknown responses. Their durable intent/page
    # remains available; later attempts fail cache validation or pending-intent gate.
    require(result['pagination'] == 'TERMINATED_FOR_OBSERVATION', 'CAPTURE_INCOMPLETE_REQUIRES_REVIEW')
    core.verify(core.encode(result), core.digest(core.encode(result)), core.digest(scope_raw))
    journal.append('FINAL', dict(finished_utc=result['observation_finished_utc'], archive_sha256=core.digest(core.encode(result))))
    return dict(archive=result, receipt=receipt(result, request, journal, identities+1, new_calls))


def receipt(result, request, journal, identities, new_calls):
    return dict(schema='labbit.dr.cloudwatch-collector-receipt.v1', collection_id=request['collection_id'],
                representation=journal.rows[0]['value']['representation'], archive_sha256=core.digest(core.encode(result)),
                journal_head_sha256=journal.last, committed_records=len(journal.rows), identity_attempts=identities,
                log_calls_this_session=new_calls, pages=len(result['pages']), status='NOT_VERIFIED',
                execution_gate='HOLD', recovery_authorized=False, remote_archive_verified=False,
                independent_qa_verified=False, remaining_not_verified=list(core.UNVERIFIED))


def collect_live(scope_raw, request_raw, path, credentials, *, create=False):
    """Explicit opt-in library entry point, no CLI. Does not upload/export plaintext.

    Returns full decrypted archive to its approved in-process caller. Caller must
    not print it or put it in Git/Slack. DPAPI journal stays user/machine-bound.
    """
    validate_request(scope_raw, request_raw, live=True)
    binding = core.digest(scope_raw+b'\0'+request_raw)
    reader = None
    try:
        with Journal(path, binding, WindowsProtection(), create=create) as journal:
            reader = build_reader(scope_raw, request_raw, credentials)
            return collect(scope_raw, request_raw, journal, reader, live=True)
    except Exception:
        return dict(receipt=dict(status='NOT_VERIFIED', reason_code='COLLECTOR_BLOCKED_REVIEW_REQUIRED',
            execution_gate='HOLD', recovery_authorized=False, remaining_not_verified=list(core.UNVERIFIED)))
    finally:
        if reader is not None: reader.close()
