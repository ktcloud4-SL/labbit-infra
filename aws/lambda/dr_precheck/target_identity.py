"""Read-only TARGET_IDENTITY observations; no business verdict or recovery action.

The observation schema is a proposed collector/predicate seam, not the section 11
post-verdict wire. Never feed collection_complete directly into a recovery gate.
"""
import re

from .contract import MAX_BYTES, encoded, stamp, utcnow, valid_run_id, valid_target

REGION = "ap-northeast-3"
OPERATIONS = {"sts": "get_caller_identity", "rds": "describe_db_instances", "eks": "describe_cluster"}
PATTERNS = {
    "Account": r"[0-9]{12}",
    "Arn": r"arn:aws:(?:iam|sts)::[0-9]{12}:[A-Za-z0-9+=,.@_:/-]{1,1024}",
    "DBInstanceIdentifier": r"[A-Za-z][A-Za-z0-9-]{0,62}",
    "DBInstanceArn": r"arn:aws:rds:[a-z0-9-]+:[0-9]{12}:db:[A-Za-z][A-Za-z0-9-]{0,62}",
    "name": r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}",
    "arn": r"arn:aws:eks:[a-z0-9-]+:[0-9]{12}:cluster/[A-Za-z0-9][A-Za-z0-9_-]{0,99}",
}
FIELDS = {"sts": ("Account", "Arn"), "rds": ("DBInstanceIdentifier", "DBInstanceArn"), "eks": ("name", "arn")}


def aws_client(service, region):
    """Use the AWS provider chain (Lambda role); never accept keys/endpoints in input."""
    import boto3
    from botocore.config import Config
    if service not in (*OPERATIONS, "cloudwatch") or region != REGION:
        raise ValueError("INVALID_QUERY_SCOPE")
    return boto3.Session(region_name=region).client(
        service, region_name=region,
        endpoint_url=f"https://{'monitoring' if service == 'cloudwatch' else service}.{region}.amazonaws.com",
        config=Config(connect_timeout=3, read_timeout=5,
                      retries={"mode": "standard", "total_max_attempts": 1},
                      ignore_configured_endpoint_urls=True),
    )


def query_error(error):
    """A fixed allowlist only. Provider messages, URLs and arbitrary codes stay out."""
    response = getattr(error, "response", None)
    detail = response.get("Error") if isinstance(response, dict) else None
    code = detail.get("Code") if isinstance(detail, dict) else None
    if not isinstance(code, str):
        code = None
    groups = (
        (("AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "UnauthorizedException"), "ACCESS_DENIED", False),
        (("DBInstanceNotFound", "DBInstanceNotFoundFault", "ResourceNotFoundException"), "NOT_FOUND", False),
        (("ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId", "UnrecognizedClientException", "SignatureDoesNotMatch"), "AUTHENTICATION_FAILED", False),
        (("Throttling", "ThrottlingException", "ThrottlingFault", "TooManyRequestsException", "RequestLimitExceeded"), "THROTTLED", True),
        (("ServiceUnavailable", "ServiceUnavailableException", "InternalFailure", "InternalServerError", "ServerException"), "SERVICE_UNAVAILABLE", True),
    )
    for codes, safe, retryable in groups:
        if code in codes:
            return safe, retryable
    # SDK is lazy-imported so the package remains importable without credentials/SDK.
    try:
        from botocore import exceptions as e
        if isinstance(error, (e.NoCredentialsError, e.PartialCredentialsError, e.CredentialRetrievalError)):
            return "CREDENTIALS_UNAVAILABLE", False
        if isinstance(error, (e.ConnectTimeoutError, e.ReadTimeoutError)):
            return "TIMEOUT", True
        if isinstance(error, (e.EndpointConnectionError, e.ConnectionClosedError)):
            return "CONNECTION_FAILED", True
    except ImportError:
        pass
    if isinstance(error, TimeoutError):
        return "TIMEOUT", True
    return "QUERY_FAILED", False


def selected_fields(service, response):
    """Keep usable facts even in partial responses; do not compare them to the plan."""
    source = response if isinstance(response, dict) else {}
    if service == "rds":
        instances = source.get("DBInstances")
        source = instances[0] if isinstance(instances, list) and len(instances) == 1 else {}
    elif service == "eks":
        source = source.get("cluster")
    source = source if isinstance(source, dict) else {}
    data, missing = {}, []
    for field in FIELDS[service]:
        value = source.get(field)
        if isinstance(value, str) and re.fullmatch(PATTERNS[field], value, flags=re.ASCII):
            data[field] = value
        else:
            missing.append(field)
    return data, missing


def observe(service, parameters, client_factory, clock):
    record = {"operation": OPERATIONS[service], "requested_region": REGION,
              "parameters": parameters, "started_at_utc": stamp(clock()),
              "observed_at_utc": None, "data": {}, "missing_fields": [],
              "query_state": "QUERY_FAILED", "reason_code": "QUERY_FAILED", "retryable": False}
    client = None
    try:
        client = client_factory(service, REGION)
        response = getattr(client, OPERATIONS[service])(**parameters)
        record["observed_at_utc"] = stamp(clock())  # response receipt, not atomic cross-service snapshot
        data, missing = selected_fields(service, response)
        record.update(data=data, missing_fields=missing,
                      query_state="INVALID_RESPONSE" if missing else "OBSERVED",
                      reason_code="REQUIRED_FIELDS_UNAVAILABLE" if missing else "QUERY_SUCCEEDED")
    except Exception as error:
        reason, retryable = query_error(error)
        record.update(reason_code=reason, retryable=retryable)
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass  # no provider error text or cleanup error may replace useful observations
    record["completed_at_utc"] = stamp(clock())
    return record


def collect_target_identity(request, *, client_factory=None, clock=utcnow):
    """Collect one plan's identities. Fresh calls on every invocation; no caching.

    STS guards the account before RDS/EKS reads, as osaka_prepare.py does. On an
    unknown/mismatched caller, retain STS facts and mark the other reads unqueried.
    The predicate must evaluate those facts (including mismatches), not merely
    test collection_complete. RDS failure does not suppress the EKS observation.
    """
    if (not isinstance(request, dict) or set(request) != {"run_id", "target", "plan_ref"}
            or len(encoded(request)) > MAX_BYTES or not valid_run_id(request.get("run_id"))
            or not valid_target(request.get("target"))
            or not isinstance(request.get("plan_ref"), str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}", request["plan_ref"], flags=re.ASCII) is None):
        raise ValueError("INVALID_IDENTITY_REQUEST")
    target = dict(request["target"])
    factory = client_factory or aws_client
    started = stamp(clock())
    observations = {"sts": observe("sts", {}, factory, clock)}
    sts = observations["sts"]
    identity = sts["data"]
    scope_confirmed = (sts["query_state"] == "OBSERVED"
                       and identity["Account"] == target["account_id"]
                       and identity["Arn"].split(":")[4] == target["account_id"])
    for service, params in (("rds", {"DBInstanceIdentifier": target["db_instance_id"]}),
                            ("eks", {"name": target["eks_cluster_name"]})):
        if scope_confirmed:
            observations[service] = observe(service, params, factory, clock)
        else:
            observations[service] = {"operation": OPERATIONS[service], "requested_region": REGION,
                                     "parameters": params, "started_at_utc": None,
                                     "observed_at_utc": None, "completed_at_utc": None,
                                     "data": {}, "missing_fields": [], "query_state": "NOT_QUERIED",
                                     "reason_code": "CALLER_SCOPE_UNCONFIRMED", "retryable": False}
    return {"schema_version": "labbit.dr.target-identity-observation.v0.1-proposal",
            "check_id": "TARGET_IDENTITY", "source": "AWS_STS_RDS_EKS",
            "run_id": request["run_id"], "target": target, "plan_ref": request["plan_ref"],
            "started_at_utc": started, "collected_at_utc": stamp(clock()),
            "observations": observations,
            "collection_complete": all(x["query_state"] == "OBSERVED" for x in observations.values()),
            "execution_gate": "HOLD", "recovery_authorized": False}
