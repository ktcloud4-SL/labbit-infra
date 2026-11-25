"""Guarded SDK boundary for a future approved 2B caller; no CLI or auto-call.

Constructing clients performs no API call. Tests use explicit fake credentials,
Stubber and an in-process HTTP substitute. Approval/AssumeRole are not supplied.
"""
from datetime import datetime, timezone
from copy import deepcopy
import os
import re
from threading import Lock
from urllib.parse import parse_qsl, urlsplit

import dr_storage_probe as probe

REGION = "ap-northeast-3"
SDK_VERSION = "1.43.127"


class TransportBlocked(ValueError):
    pass


class SafeCallFailure(Exception):
    def __init__(self, error):
        detail = getattr(error, "response", {})
        detail = detail if isinstance(detail, dict) else {}
        code = detail.get("Error", {})
        code = code.get("Code") if isinstance(code, dict) else None
        allowed = {"PreconditionFailed", "412", "ConditionalRequestConflict", "409", "AccessDenied", "403",
                   "NoSuchKey", "NoSuchVersion", "404", "SlowDown"}
        code = code if isinstance(code, str) and code in allowed else "REQUEST_FAILED"
        meta = detail.get("ResponseMetadata", {})
        request_id = meta.get("RequestId") if isinstance(meta, dict) else None
        request_id = request_id if isinstance(request_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id) else None
        self.response = {"Error": {"Code": code}, "ResponseMetadata": {"RequestId": request_id}}
        super().__init__(code)


def require(condition, code):
    if not condition:
        raise TransportBlocked(code)


def stamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class SendGate:
    """One wire attempt per explicit operation, including SDK redirect handlers."""
    def __init__(self, guard):
        self.guard = guard
        self._lock = Lock()
        self._method, self._sent = None, False

    def check(self, request, **kwargs):
        require(self._method == request.method and not self._sent, "WIRE_ATTEMPT_BLOCKED")
        self.guard(request, **kwargs)
        self._sent = True

    def call(self, method, callback):
        require(self._lock.acquire(blocking=False), "CONCURRENT_OPERATION_BLOCKED")
        try:
            self._method, self._sent = method, False
            return callback()
        finally:
            self._method, self._sent = None, False
            self._lock.release()


class StorageTransport:
    """Short-lived caller-owned context, not a global claim or policy evaluator."""
    def __init__(self, request, role, sts, s3, gates):
        self.request = probe.validate(request)
        require(role in ("writer", "qa-reader"), "INVALID_ROLE")
        self.role, self._sts, self._s3 = role, sts, s3
        self._closed, self._identity = False, None
        self._identity_ok = False
        self._put_attempted = False
        self._put_claim = Lock()
        self._gates = gates

    def verify_identity(self):
        require(not self._closed, "TRANSPORT_CLOSED")
        if self._identity is not None:
            return deepcopy(self._identity)
        role_name = f"labbit-dr-evidence-{self.request['trial_id']}-{self.role}"
        report = {"scope": "CALLER_IDENTITY_ONLY_NOT_STORAGE_OR_APPROVAL", "status": "NOT_VERIFIED",
                  "reason_code": "IDENTITY_NOT_CONFIRMED", "started_at_utc": stamp(), "request_id": None,
                  "expected_role_arn": f"arn:aws:iam::{probe.ACCOUNT}:role/{role_name}", "execution_gate": "HOLD",
                  "recovery_authorized": False, "cloud_verified": False, "independent_qa_verified": False,
                  "remaining_not_verified": list(probe.UNVERIFIED)}
        try:
            response = self._gates["sts"].call("POST", self._sts.get_caller_identity)
            metadata = response.get("ResponseMetadata", {})
            request_id = metadata.get("RequestId")
            require(type(metadata.get("HTTPStatusCode")) is int and metadata["HTTPStatusCode"] == 200
                    and isinstance(request_id, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", request_id)), "IDENTITY_EVIDENCE_MISSING")
            report["request_id"] = request_id
            arn = response.get("Arn")
            match = re.fullmatch(rf"arn:aws:sts::{probe.ACCOUNT}:assumed-role/{re.escape(role_name)}/([A-Za-z0-9_+=,.@-]{{1,64}})", arn) if isinstance(arn, str) else None
            user_id = response.get("UserId")
            require(response.get("Account") == probe.ACCOUNT and match is not None
                    and isinstance(user_id, str) and bool(re.fullmatch(r"[A-Za-z0-9]{1,128}:" + re.escape(match[1]), user_id)), "CALLER_ROLE_OR_ACCOUNT_MISMATCH")
        except TransportBlocked as error:
            report.update(status="FAIL" if str(error) == "CALLER_ROLE_OR_ACCOUNT_MISMATCH" else "NOT_VERIFIED", reason_code=str(error))
        except Exception:
            report["reason_code"] = "IDENTITY_QUERY_FAILED"
        else:
            self._identity_ok = True
            report.update(status="PASS", reason_code="EXPECTED_ASSUMED_ROLE_OBSERVED")
        report["completed_at_utc"] = stamp()
        self._identity = deepcopy(report)
        return deepcopy(report)

    def _scope(self, parameters, *, write):
        require(not self._closed and self._identity_ok, "IDENTITY_GATE_CLOSED")
        binding = probe.binding(self.request, "baseline")
        common = {"Bucket", "Key", "ExpectedBucketOwner"}
        expected = common | ({"Body", "ContentType", "IfNoneMatch"} if write else {"VersionId"} if self.role == "qa-reader" else set())
        require(set(parameters) == expected and parameters.get("Bucket") == binding["bucket"]
                and parameters.get("Key") == binding["key"] and parameters.get("ExpectedBucketOwner") == probe.ACCOUNT, "REQUEST_SCOPE_MISMATCH")
        if write:
            require(self.role == "writer" and not self._put_attempted, "WRITE_NOT_ALLOWED_OR_ALREADY_ATTEMPTED")
            require(parameters.get("IfNoneMatch") == "*" and parameters.get("ContentType") == "application/json"
                    and type(parameters.get("Body")) is bytes and parameters["Body"] in (probe.fixture(self.request), probe.fixture(self.request, "conflict")), "SYNTHETIC_CREATE_REQUIRED")
        elif self.role == "qa-reader":
            value = parameters["VersionId"]
            require(isinstance(value, str) and value != "null" and bool(re.fullmatch(r"[A-Za-z0-9+/=._-]{1,1024}", value)), "PINNED_VERSION_REQUIRED")

    def put_object(self, **parameters):
        with self._put_claim:
            self._scope(parameters, write=True)
            self._put_attempted = True
        try:
            return self._gates["s3"].call("PUT", lambda: self._s3.put_object(**parameters))
        except Exception as error:
            raise SafeCallFailure(error) from None

    def get_object(self, **parameters):
        self._scope(parameters, write=False)
        try:
            return self._gates["s3"].call("GET", lambda: self._s3.get_object(**parameters))
        except Exception as error:
            raise SafeCallFailure(error) from None

    def close(self):
        self._closed, self._identity_ok = True, False
        failed = False
        for client in (self._s3, self._sts):
            try:
                client.close()
            except Exception:
                failed = True
        return {"closed": True, "client_close_failed": failed, "execution_gate": "HOLD"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def endpoint_guard(service, request_scope, role):
    bucket = request_scope["bucket"]
    key = probe.binding(request_scope, "baseline")["key"]
    expected_host = f"{bucket}.s3.{REGION}.amazonaws.com" if service == "s3" else f"sts.{REGION}.amazonaws.com"
    def check(request, **_):
        url = urlsplit(request.url)
        require(url.scheme == "https" and url.hostname == expected_host and url.port in (None, 443)
                and url.username is None and url.password is None and not url.fragment, "ENDPOINT_BLOCKED")
        if service == "sts":
            require(request.method == "POST" and url.path in ("", "/") and not url.query, "ENDPOINT_BLOCKED")
        else:
            query = parse_qsl(url.query, keep_blank_values=True, strict_parsing=True)
            require(request.method in ("PUT", "GET") and url.path == "/" + key, "ENDPOINT_BLOCKED")
            require(all(k in ("versionId", "x-id") for k, _ in query) and len({k for k, _ in query}) == len(query), "ENDPOINT_BLOCKED")
            fields = dict(query)
            require("x-id" not in fields or fields["x-id"] == ("PutObject" if request.method == "PUT" else "GetObject"), "ENDPOINT_BLOCKED")
            require((role == "qa-reader" and request.method == "GET" and bool(fields.get("versionId"))) or
                    (role == "writer" and "versionId" not in fields), "ENDPOINT_BLOCKED")
    return check


def build_transport(request, role, credentials):
    """No API call here. A future caller must authorize STS/Put/Get separately.

    Explicit temporary credentials must already belong to the reviewed role.
    No profile, default credential chain, AssumeRole or credential refresh.
    """
    request = probe.validate(request)
    require(role in ("writer", "qa-reader"), "INVALID_ROLE")
    require(isinstance(credentials, dict) and set(credentials) == {"access_key_id", "secret_access_key", "session_token"}
            and all(isinstance(v, str) and 1 <= len(v) <= 16384 and v.strip() == v and not any(c.isspace() for c in v) for v in credentials.values()), "EXPLICIT_TEMPORARY_CREDENTIALS_REQUIRED")
    clients, gates = [], {}
    try:
        import botocore
        from botocore.config import Config
        from botocore.session import Session
        require(botocore.__version__ == SDK_VERSION, "PINNED_SDK_REQUIRED")
        session = Session()
        # An instance value of None falls through the SDK provider chain.
        # A config-store override keeps an ambient AWS_PROFILE out as well.
        session.get_component("config_store").set_config_variable("profile", None)
        for key, value in {"config_file": os.devnull, "credentials_file": os.devnull, "region": REGION}.items():
            session.set_config_variable(key, value)
        session.set_credentials(credentials["access_key_id"], credentials["secret_access_key"], credentials["session_token"])
        config = Config(region_name=REGION, signature_version="v4", connect_timeout=3, read_timeout=5,
                        defaults_mode="standard",
                        retries={"mode": "standard", "total_max_attempts": 1}, proxies={},
                        ignore_configured_endpoint_urls=True, use_fips_endpoint=False, use_dualstack_endpoint=False,
                        s3={"addressing_style": "virtual"})
        for service in ("sts", "s3"):
            client = session.create_client(service, region_name=REGION, use_ssl=True, verify=True,
                                           endpoint_url=f"https://{service}.{REGION}.amazonaws.com", config=config)
            clients.append(client)
            gates[service] = SendGate(endpoint_guard(service, request, role))
            client.meta.events.register_first(f"before-send.{service}.*", gates[service].check)
        return StorageTransport(request, role, clients[0], clients[1], gates)
    except Exception:
        for client in clients:
            try:
                client.close()
            except Exception:
                pass
        raise TransportBlocked("SDK_CLIENT_SETUP_FAILED") from None
