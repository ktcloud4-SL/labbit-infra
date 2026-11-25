"""Explicit Archive-only storage library. No CLI, auto invocation or credentials.

Caller approvals are references, not authenticated authorization. SDK-derived
CloudWatch JSON is not AWS wire attestation. All reports retain DR HOLD/4NV.
"""
import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import os
import re
from threading import Lock
from urllib.parse import parse_qsl, urlsplit

import dr_cloudwatch_archive as core
import dr_cloudwatch_collector as collector
from dr_archive_journal import Journal, WindowsProtection
from dr_storage_transport import SendGate
from dr_storage_verify import require, strict_json, utc

MAX_PACKAGE = 16_100_000
REGION, ACCOUNT = collector.REGION, collector.ACCOUNT
SDK_REPRESENTATION = 'SDK_PARSED_RESPONSE_CANONICAL_JSON_NOT_HTTP_WIRE'
REQUEST_KEYS = set('schema mode account_id region bucket archive_id collection_id scope_sha256 collector_request_sha256 archive_sha256 source_commit role role_arn role_id approval_reference non_seoul_path_reference owner_reference budget_retention_reference work_start_utc work_end_utc max_resume_age_seconds manifest_sha256 execute_aws_read execute_upload execute_delete recovery_authorized execution_gate'.split())
RECEIPT_KEYS = set('schema collection_id representation archive_sha256 journal_head_sha256 committed_records identity_attempts log_calls_this_session pages status execution_gate recovery_authorized remote_archive_verified independent_qa_verified remaining_not_verified'.split())


def now(): return datetime.now(timezone.utc).isoformat()


def hashed(value):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{64}', value) is not None


def validate_request(raw, *, live):
    require(type(raw) is bytes and 0 < len(raw) <= 65536, 'STORAGE_REQUEST_SIZE')
    r = strict_json(raw)
    require(set(r) == REQUEST_KEYS and r['schema'] == 'labbit.dr.archive-storage-request.v1', 'STORAGE_REQUEST_SCHEMA')
    require(r['role'] in ('writer', 'qa_reader'), 'ARCHIVE_ROLE')
    writer = r['role'] == 'writer'
    require(r['mode'] == (('APPROVED_UPLOAD' if writer else 'APPROVED_READBACK') if live else 'SYNTHETIC')
            and r['execute_aws_read'] is live and r['execute_upload'] is (live and writer)
            and r['execute_delete'] is False and r['recovery_authorized'] is False and r['execution_gate'] == 'HOLD', 'STORAGE_EXPLICIT_MODE')
    require(r['account_id'] == ACCOUNT and r['region'] == REGION, 'STORAGE_TARGET')
    require(isinstance(r['bucket'], str) and len(r['bucket']) <= 63
            and re.fullmatch(rf'labbit-osaka-dr-evidence-{ACCOUNT}(?:-[a-z0-9]+(?:-[a-z0-9]+)*)?', r['bucket']), 'ARCHIVE_BUCKET')
    for field, maximum in [('archive_id', 48), ('collection_id', 32)]:
        require(isinstance(r[field], str) and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,'+str(maximum-1)+'}', r[field]), 'ARCHIVE_IDENTIFIER')
    require(r['role_arn'] == f"arn:aws:iam::{ACCOUNT}:role/labbit-dr-archive-{r['collection_id']}-{r['role']}"
            and isinstance(r['role_id'], str) and re.fullmatch(r'AROA[A-Z0-9]{16,32}', r['role_id']), 'ARCHIVE_ROLE_IDENTITY')
    require(all(hashed(r[k]) for k in ('scope_sha256', 'collector_request_sha256', 'archive_sha256'))
            and isinstance(r['source_commit'], str) and re.fullmatch(r'[a-f0-9]{40}', r['source_commit']), 'ARCHIVE_HASH_BINDING')
    require(r['manifest_sha256'] is None if writer else hashed(r['manifest_sha256']), 'MANIFEST_HASH_REQUIRED')
    for field in ('approval_reference', 'non_seoul_path_reference', 'owner_reference', 'budget_retention_reference'):
        require(isinstance(r[field], str) and 0 < len(r[field].strip()) <= 256, 'STORAGE_REFERENCE_REQUIRED')
    require(0 < (utc(r['work_end_utc'])-utc(r['work_start_utc'])).total_seconds() <= 3600
            and type(r['max_resume_age_seconds']) is int and 1 <= r['max_resume_age_seconds'] <= 3600, 'STORAGE_WORK_WINDOW')
    return r


def destination(r):
    return dict(bucket=r['bucket'], key=f"cloudwatch-archive/{r['archive_id']}/{r['collection_id']}/archive.json",
                account_id=ACCOUNT, region=REGION)


def prepare_package(scope_raw, collector_request_raw, capture, source_commit, integrity_checked_utc, *, live=False):
    collector.validate_request(scope_raw, collector_request_raw, live=live)
    require(isinstance(capture, dict) and set(capture) == {'archive', 'receipt'}, 'CAPTURE_REQUIRED')
    value = dict(schema='labbit.dr.archive-storage-package.v1', synthetic=not live,
                 source_commit=source_commit, integrity_checked_utc=integrity_checked_utc,
                 collector_request_base64=base64.b64encode(collector_request_raw).decode(),
                 archive=deepcopy(capture['archive']), collector_receipt=deepcopy(capture['receipt']))
    raw = core.encode(value)
    validate_package(raw, core.digest(raw), live=live)
    return raw


def validate_package(raw, expected_sha256, *, live):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_PACKAGE and hashed(expected_sha256)
            and core.digest(raw) == expected_sha256, 'PACKAGE_HASH_OR_SIZE')
    p = strict_json(raw)
    require(set(p) == {'schema', 'synthetic', 'source_commit', 'integrity_checked_utc', 'collector_request_base64', 'archive', 'collector_receipt'}
            and p['schema'] == 'labbit.dr.archive-storage-package.v1' and p['synthetic'] is (not live)
            and isinstance(p['source_commit'], str) and re.fullmatch(r'[a-f0-9]{40}', p['source_commit']), 'PACKAGE_SCHEMA')
    archive, receipt = p['archive'], p['collector_receipt']
    require(isinstance(archive, dict) and isinstance(receipt, dict) and set(receipt) == RECEIPT_KEYS, 'CAPTURE_RECEIPT')
    scope_raw = base64.b64decode(archive['plan_base64'], validate=True)
    request_raw = base64.b64decode(p['collector_request_base64'], validate=True)
    scope, request = collector.validate_request(scope_raw, request_raw, live=live)
    archive_raw = core.encode(archive)
    core.verify(archive_raw, core.digest(archive_raw), core.digest(scope_raw))
    require(utc(p['integrity_checked_utc']) >= utc(archive['observation_finished_utc']), 'INTEGRITY_TIME')
    require(receipt['schema'] == 'labbit.dr.cloudwatch-collector-receipt.v1'
            and receipt['collection_id'] == request['collection_id'] and receipt['archive_sha256'] == core.digest(archive_raw)
            and receipt['representation'] == (SDK_REPRESENTATION if live else 'SYNTHETIC_ONLY')
            and hashed(receipt['journal_head_sha256']) and receipt['pages'] == len(archive['pages'])
            and all(type(receipt[k]) is int and 0 <= receipt[k] <= 100 for k in ('committed_records', 'identity_attempts', 'log_calls_this_session', 'pages'))
            and receipt['status'] == 'NOT_VERIFIED' and receipt['execution_gate'] == 'HOLD'
            and all(receipt[k] is False for k in ('recovery_authorized', 'remote_archive_verified', 'independent_qa_verified'))
            and receipt['remaining_not_verified'] == core.UNVERIFIED, 'CAPTURE_RECEIPT_MISMATCH')
    return p, dict(archive_id=scope['trial_id'], collection_id=request['collection_id'], scope_sha256=core.digest(scope_raw),
                   collector_request_sha256=core.digest(request_raw), archive_sha256=core.digest(raw), source_commit=p['source_commit'])


def bind_package(raw, r, *, live):
    p, binding = validate_package(raw, r['archive_sha256'], live=live)
    require(all(r[k] == v for k, v in binding.items()), 'PACKAGE_REQUEST_MISMATCH')
    return p


def version(value):
    require(isinstance(value, str) and value != 'null' and re.fullmatch(r'[A-Za-z0-9+/=._-]{1,1024}', value), 'PINNED_VERSION_REQUIRED')
    return value


def metadata(response):
    require(isinstance(response, dict), 'STORAGE_RESPONSE')
    meta = response.get('ResponseMetadata', {})
    require(type(meta.get('HTTPStatusCode')) is int and meta['HTTPStatusCode'] == 200
            and isinstance(meta.get('RequestId'), str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', meta['RequestId']), 'STORAGE_RESPONSE_METADATA')
    return meta['RequestId']


def identity(response, r):
    request_id = metadata(response)
    name = r['role_arn'].rsplit('/', 1)[1]
    match = re.fullmatch(rf'arn:aws:sts::{ACCOUNT}:assumed-role/{re.escape(name)}/([A-Za-z0-9_+=,.@-]{{2,64}})', response.get('Arn', ''))
    require(response.get('Account') == ACCOUNT and match is not None and response.get('UserId') == r['role_id']+':'+match[1], 'ARCHIVE_IDENTITY_MISMATCH')
    return dict(account=ACCOUNT, arn=response['Arn'], user_id=response['UserId'], request_id=request_id)


class ArchiveTransport:
    """Trusted SDK injection boundary; runner below supplies durable intent gating."""
    def __init__(self, request, sts, s3, gates):
        self.r, self.sts, self.s3, self.gates = request, sts, s3, gates
        self.closed, self.identity_ok, self.put_attempted = False, False, False
        self.lock, self.expected_version, self.operation = Lock(), None, None

    def verify_identity(self):
        require(not self.closed, 'ARCHIVE_TRANSPORT_CLOSED')
        self.identity_ok = False
        try:
            result = self.gates['sts'].call('POST', self.sts.get_caller_identity)
            identity(result, self.r)
        except Exception: raise ValueError('ARCHIVE_IDENTITY_NOT_CONFIRMED') from None
        self.identity_ok = True
        return result

    def put(self, raw):
        require(self.lock.acquire(blocking=False), 'ARCHIVE_CONCURRENT_OPERATION')
        try:
            require(not self.closed and self.identity_ok and self.r['role'] == 'writer' and not self.put_attempted, 'ARCHIVE_WRITE_BLOCKED')
            bind_package(raw, self.r, live=True)
            self.put_attempted, self.operation, self.expected_version = True, 'PUT', None
            d = destination(self.r)
            try:
                return self.gates['s3'].call('PUT', lambda: self.s3.put_object(Bucket=d['bucket'], Key=d['key'],
                    ExpectedBucketOwner=ACCOUNT, Body=raw, ContentType='application/json', ServerSideEncryption='AES256', IfNoneMatch='*'))
            except Exception: raise ValueError('ARCHIVE_PUT_OUTCOME_UNKNOWN') from None
        finally: self.lock.release()

    def get(self, pinned_version):
        require(self.lock.acquire(blocking=False), 'ARCHIVE_CONCURRENT_OPERATION')
        try:
            require(not self.closed and self.identity_ok, 'ARCHIVE_READ_BLOCKED')
            self.expected_version, self.operation = version(pinned_version), 'GET'
            d = destination(self.r)
            try:
                return self.gates['s3'].call('GET', lambda: self.s3.get_object(Bucket=d['bucket'], Key=d['key'],
                    ExpectedBucketOwner=ACCOUNT, VersionId=pinned_version))
            except Exception: raise ValueError('ARCHIVE_GET_NOT_CONFIRMED') from None
        finally: self.lock.release()

    def wire(self, request, **_):
        url = urlsplit(request.url); d = destination(self.r)
        require(url.scheme == 'https' and url.hostname == f"{d['bucket']}.s3.{REGION}.amazonaws.com"
                and url.port in (None, 443) and not url.username and not url.password and not url.fragment
                and url.path == '/'+d['key'] and request.method == self.operation, 'ARCHIVE_ENDPOINT_BLOCKED')
        query = parse_qsl(url.query, keep_blank_values=True, strict_parsing=True)
        require(len(query) == len(dict(query)) and all(k in ('versionId', 'x-id') for k, _ in query), 'ARCHIVE_QUERY_BLOCKED')
        q = dict(query)
        require(q.get('x-id', 'PutObject' if self.operation == 'PUT' else 'GetObject') == ('PutObject' if self.operation == 'PUT' else 'GetObject'), 'ARCHIVE_QUERY_BLOCKED')
        def header(name):
            value = request.headers.get(name)
            return value.decode('ascii') if isinstance(value, bytes) else value
        require(header('x-amz-expected-bucket-owner') == ACCOUNT, 'ARCHIVE_OWNER_HEADER')
        if self.operation == 'PUT':
            require(self.r['role'] == 'writer' and 'versionId' not in q and header('If-None-Match') == '*'
                    and header('x-amz-server-side-encryption') == 'AES256', 'ARCHIVE_CONDITIONAL_CREATE_REQUIRED')
        else: require(self.operation == 'GET' and q.get('versionId') == self.expected_version, 'ARCHIVE_PINNED_GET_REQUIRED')

    def close(self):
        self.closed, self.identity_ok = True, False
        failed = False
        for client in (self.s3, self.sts):
            try: client.close()
            except Exception: failed = True
        return dict(closed=True, client_close_failed=failed)


def build_transport(request_raw, credentials):
    """Construct clients without API calls. No profile/default chain or AssumeRole."""
    r = validate_request(request_raw, live=True)
    require(isinstance(credentials, dict) and set(credentials) == {'access_key_id', 'secret_access_key', 'session_token'}
            and all(isinstance(v, str) and 0 < len(v) <= 16384 and not any(c.isspace() for c in v) for v in credentials.values()), 'EXPLICIT_TEMPORARY_CREDENTIALS_REQUIRED')
    clients = []
    try:
        import botocore
        from botocore.config import Config
        from botocore.session import Session
        require(botocore.__version__ == collector.SDK_VERSION, 'PINNED_SDK_REQUIRED')
        session = Session(); session.get_component('config_store').set_config_variable('profile', None)
        for key, value in dict(config_file=os.devnull, credentials_file=os.devnull, region=REGION).items(): session.set_config_variable(key, value)
        session.set_credentials(credentials['access_key_id'], credentials['secret_access_key'], credentials['session_token'])
        config = Config(region_name=REGION, signature_version='v4', defaults_mode='standard', connect_timeout=3, read_timeout=5,
                        retries={'mode':'standard', 'total_max_attempts':1}, proxies={}, ignore_configured_endpoint_urls=True,
                        use_fips_endpoint=False, use_dualstack_endpoint=False, s3={'addressing_style':'virtual'})
        for service in ('sts', 's3'):
            clients.append(session.create_client(service, region_name=REGION, use_ssl=True, verify=True,
                endpoint_url=f'https://{service}.{REGION}.amazonaws.com', config=config))
        gates = {'sts':SendGate(lambda request, **kw: collector.wire_guard('sts', request, **kw))}
        transport = ArchiveTransport(r, *clients, gates)
        gates['s3'] = SendGate(transport.wire)
        for service, client in zip(('sts','s3'), clients): client.meta.events.register_first(f'before-send.{service}.*', gates[service].check)
        return transport
    except Exception:
        for client in clients:
            try: client.close()
            except Exception: pass
        raise ValueError('ARCHIVE_SDK_SETUP_BLOCKED') from None


def check_read(response, r, pinned, *, live):
    body = response.get('Body') if isinstance(response, dict) else None
    try:
        request_id = metadata(response)
        require(version(response.get('VersionId')) == pinned and response.get('DeleteMarker') is not True, 'ARCHIVE_VERSION_MISMATCH')
        require(response.get('ServerSideEncryption') == 'AES256' and response.get('ContentType') == 'application/json', 'ARCHIVE_ENCRYPTION_OR_TYPE')
        length = response.get('ContentLength')
        require(type(length) is int and 0 < length <= MAX_PACKAGE, 'ARCHIVE_CONTENT_LENGTH')
        raw = body.read(MAX_PACKAGE+1)
        require(type(raw) is bytes and len(raw) == length, 'ARCHIVE_BODY_INCOMPLETE')
        p = bind_package(raw, r, live=live)
        modified = response.get('LastModified')
        require(isinstance(modified, datetime) and modified.tzinfo is not None and modified.utcoffset().total_seconds() == 0, 'ARCHIVE_VERSION_TIME')
        return dict(version_id=pinned, sha256=core.digest(raw), bytes=len(raw), server_side_encryption='AES256',
                    version_created_utc=modified.isoformat(), integrity_checked_utc=p['integrity_checked_utc'], request_id=request_id)
    finally:
        if body is not None: body.close()


def validate_manifest(raw, expected_sha, r):
    require(type(raw) is bytes and 0 < len(raw) <= 65536 and hashed(expected_sha) and core.digest(raw) == expected_sha, 'MANIFEST_HASH')
    m = strict_json(raw)
    require(core.encode(m) == raw, 'MANIFEST_CANONICAL_BYTES_REQUIRED')
    require(set(m) == {'schema','destination','binding','version_id','bytes','version_created_utc','integrity_checked_utc','preserve_until_utc','writer_identity','writer_request_sha256','status','execution_gate','recovery_authorized','remaining_not_verified'}
            and m['schema'] == 'labbit.dr.archive-version-manifest.v1' and m['destination'] == destination(r), 'MANIFEST_DESTINATION')
    require(m['binding'] == {k:r[k] for k in ('archive_id','collection_id','scope_sha256','collector_request_sha256','archive_sha256','source_commit')}
            and version(m['version_id']) and type(m['bytes']) is int and 0 < m['bytes'] <= MAX_PACKAGE
            and hashed(m['writer_request_sha256']), 'MANIFEST_BINDING')
    base = max(utc(m['version_created_utc']), utc(m['integrity_checked_utc']))
    require(utc(m['preserve_until_utc']) >= base+timedelta(days=30) and m['status'] == 'NOT_VERIFIED'
            and m['execution_gate'] == 'HOLD' and m['recovery_authorized'] is False and m['remaining_not_verified'] == core.UNVERIFIED, 'MANIFEST_RETENTION_OR_GATE')
    writer = m['writer_identity']
    require(isinstance(writer, dict) and set(writer) == {'account','arn','user_id','request_id'}
            and writer['account'] == ACCOUNT and isinstance(writer['arn'], str)
            and re.fullmatch(rf"arn:aws:sts::{ACCOUNT}:assumed-role/labbit-dr-archive-{re.escape(r['collection_id'])}-writer/[A-Za-z0-9_+=,.@-]{{2,64}}", writer['arn'])
            and isinstance(writer['user_id'], str) and re.fullmatch(r'AROA[A-Z0-9]{16,32}:[A-Za-z0-9_+=,.@-]{2,64}', writer['user_id']), 'MANIFEST_WRITER_IDENTITY')
    require(writer['user_id'].split(':', 1)[1] == writer['arn'].rsplit('/', 1)[1]
            and isinstance(writer['request_id'], str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', writer['request_id']), 'MANIFEST_WRITER_IDENTITY')
    return m


def store(request_raw, journal, transport, *, package_raw=None, manifest_raw=None, live=False, clock=now, fault=lambda *_:None):
    """Trusted injected runner. Persist intent first; no automatic retry of UNKNOWN.

    Caller retains the exact original package separately in the Collector journal.
    This separate journal holds metadata only, never plaintext or a second raw copy.
    """
    r = validate_request(request_raw, live=live); writer = r['role'] == 'writer'
    p = bind_package(package_raw, r, live=live) if writer else None
    m = validate_manifest(manifest_raw, r['manifest_sha256'], r) if not writer else None
    binding = core.digest(request_raw+b'\0'+(package_raw if writer else manifest_raw))
    require(journal.context == ('labbit.dr.archive-journal.v1:'+binding).encode(), 'STORAGE_JOURNAL_BINDING')
    def tick():
        value = clock(); t = utc(value)
        require(utc(r['work_start_utc']) <= t <= utc(r['work_end_utc']), 'STORAGE_WINDOW_EXPIRED')
        return value
    started = tick()
    # Reject future integrity/version observations before even identity or mutation.
    for observed in ([p['integrity_checked_utc']] if writer else [m['integrity_checked_utc'], m['version_created_utc']]):
        require(utc(observed) <= utc(started), 'ARCHIVE_FUTURE_OBSERVATION')
    header = dict(request_sha256=core.digest(request_raw), payload_sha256=core.digest(package_raw if writer else manifest_raw), role=r['role'], started_utc=started)
    if not journal.rows: journal.append('ARCHIVE_HEADER', header)
    else:
        old = journal.rows[0]; require(old['kind'] == 'ARCHIVE_HEADER' and {k:old['value'][k] for k in header if k != 'started_utc'} == {k:v for k,v in header.items() if k != 'started_utc'}, 'STORAGE_HEADER')
        age = (utc(started)-utc(old['value']['started_utc'])).total_seconds()
        require(0 <= age <= r['max_resume_age_seconds'], 'STORAGE_RESUME_EXPIRED')
    put, read, final, who, pending = None, None, None, None, None
    prior = journal.rows[0]['value']['started_utc']; attempts = 0
    for row in journal.rows[1:]:
        kind, value = row['kind'], row['value']
        require(final is None and isinstance(value, dict) and utc(value['at_utc']) >= utc(prior), 'STORAGE_RECORD_ORDER')
        prior = value['at_utc']
        if kind == 'IDENTITY_INTENT':
            require(pending is None and read is None and attempts < 8, 'STORAGE_STATE'); attempts += 1; pending = (kind,row['seq'])
        elif kind == 'IDENTITY':
            require(pending == ('IDENTITY_INTENT',value['intent_seq']), 'STORAGE_STATE')
            who = identity(value['response'], r); pending = None
        elif kind == 'PUT_INTENT':
            require(writer and pending is None and put is None and who is not None, 'STORAGE_STATE'); pending = (kind,row['seq'])
        elif kind == 'PUT_RESULT':
            require(pending == ('PUT_INTENT',value['intent_seq']) and version(value['version_id']), 'STORAGE_STATE'); put = value; pending = None
        elif kind == 'READ_INTENT':
            require(pending is None and read is None and who is not None and (not writer or put is not None), 'STORAGE_STATE')
            require(value['version_id'] == (put['version_id'] if writer else m['version_id']), 'STORAGE_STATE'); pending = (kind,row['seq'])
        elif kind == 'READ_RESULT':
            require(pending == ('READ_INTENT',value['intent_seq']), 'STORAGE_STATE'); read = value; pending = None
        elif kind == 'STORAGE_FINAL':
            require(pending is None and read is not None, 'STORAGE_STATE'); final = value
        else: raise ValueError('STORAGE_UNKNOWN_RECORD')
    require(utc(started) >= utc(prior) and pending is None, 'STORAGE_UNKNOWN_ATTEMPT_HOLD')
    def append(kind, value):
        nonlocal prior
        at = tick(); require(utc(at) >= utc(prior), 'STORAGE_RECORD_ORDER'); prior = at
        return journal.append(kind, dict(value, at_utc=at))
    if read is None:
        require(attempts < 8, 'STORAGE_IDENTITY_LIMIT')
        row = append('IDENTITY_INTENT', {}); fault('after_identity_intent')
        attempts += 1
        try: response = transport.verify_identity(); who = identity(response, r)
        except Exception: raise ValueError('ARCHIVE_IDENTITY_UNKNOWN_HOLD') from None
        safe_response = {k:response[k] for k in ('Account','Arn','UserId')}
        safe_response['ResponseMetadata'] = dict(HTTPStatusCode=200, RequestId=who['request_id'])
        append('IDENTITY', dict(intent_seq=row['seq'], response=safe_response))
        if writer and put is None:
            row = append('PUT_INTENT', {}); fault('after_put_intent')
            try: response = transport.put(package_raw)
            except Exception: raise ValueError('ARCHIVE_PUT_UNKNOWN_HOLD') from None
            fault('after_put_response')
            request_id = metadata(response)
            require(response.get('ServerSideEncryption') == 'AES256', 'ARCHIVE_PUT_ENCRYPTION')
            put = append('PUT_RESULT', dict(intent_seq=row['seq'], version_id=version(response.get('VersionId')), request_id=request_id))['value']
            fault('after_put_result')
        pinned = put['version_id'] if writer else m['version_id']
        row = append('READ_INTENT', dict(version_id=pinned)); fault('after_read_intent')
        try: observed = check_read(transport.get(pinned), r, pinned, live=live)
        except Exception: raise ValueError('ARCHIVE_READ_UNKNOWN_OR_INVALID_HOLD') from None
        fault('after_read_response')
        require(max(utc(observed['version_created_utc']), utc(observed['integrity_checked_utc'])) <= utc(tick()), 'ARCHIVE_FUTURE_OBSERVATION')
        read = append('READ_RESULT', dict(observed, intent_seq=row['seq']))['value']; fault('after_read_result')
    pinned = put['version_id'] if writer else m['version_id']
    require(read['version_id'] == pinned and read['sha256'] == r['archive_sha256'] and read['server_side_encryption'] == 'AES256', 'STORAGE_READ_BINDING')
    require(max(utc(read['version_created_utc']), utc(read['integrity_checked_utc'])) <= utc(tick()), 'ARCHIVE_FUTURE_OBSERVATION')
    if writer:
        require(read['bytes'] == len(package_raw) and read['integrity_checked_utc'] == p['integrity_checked_utc'], 'STORAGE_READ_BINDING')
        base = max(utc(read['version_created_utc']), utc(read['integrity_checked_utc']))
        m = dict(schema='labbit.dr.archive-version-manifest.v1', destination=destination(r),
                 binding={k:r[k] for k in ('archive_id','collection_id','scope_sha256','collector_request_sha256','archive_sha256','source_commit')},
                 version_id=pinned, bytes=read['bytes'], version_created_utc=read['version_created_utc'], integrity_checked_utc=read['integrity_checked_utc'],
                 preserve_until_utc=(base+timedelta(days=30)).isoformat(), writer_identity=who, writer_request_sha256=core.digest(request_raw),
                 status='NOT_VERIFIED', execution_gate='HOLD', recovery_authorized=False, remaining_not_verified=list(core.UNVERIFIED))
        validate_manifest(core.encode(m), core.digest(core.encode(m)), r)
    else:
        require(all(read[k] == m[k] for k in ('version_id','bytes','version_created_utc','integrity_checked_utc')), 'QA_MANIFEST_READ_MISMATCH')
    if final is not None:
        require(final['manifest'] == (m if writer else None), 'STORAGE_FINAL_BINDING')
        return result(r, read, m, attempts, replay=True)
    append('STORAGE_FINAL', dict(manifest=m if writer else None)); fault('after_final')
    return result(r, read, m, attempts, replay=False)


def result(r, read, manifest, attempts, *, replay):
    validate_manifest(core.encode(manifest), core.digest(core.encode(manifest)) if r['role']=='writer' else r['manifest_sha256'], r)
    return dict(manifest=deepcopy(manifest), receipt=dict(schema='labbit.dr.archive-storage-receipt.v1', role=r['role'],
        observation='PINNED_BYTES_MATCH_NOT_ACCEPTANCE', mode=r['mode'], local_replay_only=replay,
        destination=destination(r), version_id=read['version_id'], archive_sha256=r['archive_sha256'], bytes=read['bytes'],
        manifest_sha256=core.digest(core.encode(manifest)), identity_attempts=attempts, last_readback=deepcopy(read),
        status='NOT_VERIFIED', execution_gate='HOLD', recovery_authorized=False, remote_archive_verified=False,
        independent_qa_verified=False, remaining_not_verified=list(core.UNVERIFIED)))


def store_live(request_raw, path, credentials, *, package_raw=None, manifest_raw=None, create=False):
    """Explicit library only; caller separately authorizes every actual operation."""
    r = validate_request(request_raw, live=True)
    if r['role'] == 'writer': bind_package(package_raw, r, live=True)
    else: validate_manifest(manifest_raw, r['manifest_sha256'], r)
    binding = core.digest(request_raw+b'\0'+(package_raw if r['role']=='writer' else manifest_raw))
    transport = None
    try:
        with Journal(path, binding, WindowsProtection(), create=create) as journal:
            transport = build_transport(request_raw, credentials)
            return store(request_raw, journal, transport, package_raw=package_raw, manifest_raw=manifest_raw, live=True)
    except Exception:
        return dict(receipt=dict(status='NOT_VERIFIED', reason_code='ARCHIVE_STORAGE_BLOCKED_REVIEW_REQUIRED', execution_gate='HOLD',
                                 recovery_authorized=False, remaining_not_verified=list(core.UNVERIFIED)))
    finally:
        if transport is not None: transport.close()
