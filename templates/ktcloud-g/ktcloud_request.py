"""kt cloud @G network examples. Without --execute, make no API calls.

Not a Terraform replacement. No automatic retry, rollback, deletion, reconciliation,
or distributed locking. Use one approved operator and retain receipts outside Git.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
from pathlib import Path
from typing import Any

from ktcloud_demo import now, show, update_receipt
from ktcloud_g import KTCloudError, KTCloudG, JobFailed, normalize_parameters

# cidrlist is intentionally mandatory here, unlike the provider's optional field.
OPERATIONS = {
    "createNetwork": (
        {"zoneid", "account", "domainid", "ipcount"}, {"displaytext"}),
    "addNicToVirtualMachine": (
        {"networkid", "virtualmachineid"}, {"ipaddress"}),
    "associateIpAddress": (
        {"zoneid"}, {"usageplantype", "account", "domainid", "networkid"}),
    "createPortForwardingRule": (
        {"ipaddressid", "virtualmachineid", "publicport", "privateport", "protocol", "cidrlist"},
        set()),
}


def placeholder(value: Any) -> bool:
    if isinstance(value, dict):
        return any(placeholder(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(placeholder(v) for v in value)
    return isinstance(value, str) and ("<" in value or ">" in value)


def validate_request(command: str, params: dict[str, Any], *, execute: bool) -> None:
    if not isinstance(command, str) or command not in OPERATIONS:
        raise ValueError("Only the four documented example operations are allowed.")
    if not isinstance(params, dict):
        raise ValueError("parameters must be an object.")
    required, optional = OPERATIONS[command]
    if not required <= set(params) or set(params) - required - optional:
        raise ValueError(f"Invalid fields for {command}; inspect the example and official guide.")
    if any(value is None or value == "" or value == [] for value in params.values()):
        raise ValueError("Parameter values must not be empty.")
    if execute and placeholder(params):
        raise ValueError("Replace every <placeholder> with verified account/zone values.")
    normalize_parameters(params)
    for key, value in params.items():
        if key not in {"ipcount", "privateport", "publicport", "cidrlist"}:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{key} must be a nonempty string.")
    if command == "createNetwork":
        if type(params["ipcount"]) is not int or params["ipcount"] not in (32, 64, 128):
            raise ValueError("ipcount must be 32, 64, or 128; do not supply an AWS-style CIDR.")
    if "usageplantype" in params and params["usageplantype"] not in {"hourly", "monthly"}:
        raise ValueError("usageplantype must be hourly or monthly.")
    if "ipaddress" in params and not placeholder(params["ipaddress"]):
        ipaddress.IPv4Address(params["ipaddress"])
    if command == "createPortForwardingRule":
        if params["protocol"] not in {"tcp", "udp"}:
            raise ValueError("protocol must be tcp or udp.")
        for key in ("publicport", "privateport"):
            port = params[key]
            if type(port) is not int or not (1 <= port <= 10999 or 12501 <= port <= 65535):
                raise ValueError(f"{key}: allowed ports are 1..10999 or 12501..65535.")
        cidrs = params["cidrlist"]
        if not isinstance(cidrs, list) or not cidrs:
            raise ValueError("cidrlist must be a nonempty explicit list.")
        for cidr in cidrs:
            if not isinstance(cidr, str):
                raise ValueError("Every CIDR must be a string.")
            if placeholder(cidr) and not execute:
                continue
            network = ipaddress.IPv4Network(cidr, strict=True)
            if network.prefixlen == 0:
                raise ValueError("This template forbids 0.0.0.0/0. Specify an approved source CIDR.")


def load_request(filename: str, *, execute: bool = False) -> tuple[str, dict[str, Any]]:
    data = json.loads(Path(filename).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"command", "parameters"}:
        raise ValueError("JSON requires exactly command and parameters.")
    command, params = data["command"], data["parameters"]
    validate_request(command, params, execute=execute)
    return command, params


def resource_ids(value: Any, prefix: str = "") -> dict[str, str]:
    """Persist only resource identifiers, never raw responses/passwords."""
    result: dict[str, str] = {}
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if key in {"id", "networkid", "virtualmachineid", "nicid", "ipaddressid"}:
                if isinstance(child, (str, int)):
                    result[path] = str(child)
            elif isinstance(child, (dict, list)):
                result.update(resource_ids(child, path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            result.update(resource_ids(child, f"{prefix}[{index}]"))
    return result


def submit_request(client: KTCloudG, command: str, params: dict[str, Any], receipt: Path) -> None:
    """Single submission; an existing receipt blocks same-file resubmission."""
    validate_request(command, params, execute=True)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    record = {"command": command, "endpoint": client.endpoint, "request": params,
              "status": "SUBMITTING", "started_at": now()}
    try:
        fd = os.open(receipt, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError("Receipt exists. Inspect its Job/resources; do not delete it to retry.") from None
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        accepted = client.call(command, **params)
        record.update(status="ACCEPTED", job_id=accepted.get("jobid"),
                      resource_ids=resource_ids(accepted))
        update_receipt(receipt, record)
        if record["job_id"]:
            result = client.wait_job(str(record["job_id"]))
            record["resource_ids"].update(resource_ids(result))
        elif command != "createNetwork" or not record["resource_ids"]:
            raise KTCloudError("Missing Job/resource ID. Verify the result before any further action.")
        record.update(status="SUCCEEDED", finished_at=now())
        update_receipt(receipt, record)
        show({"status": record["status"], "job_id": record["job_id"],
              "resource_ids": record["resource_ids"]})
        print("API completion only: verify OS NIC, guest firewall, SSH/service connectivity separately.")
    except BaseException as exc:
        record.update(status="FAILED" if isinstance(exc, JobFailed) else "UNKNOWN",
                      last_checked_at=now())
        update_receipt(receipt, record)
        print(f"Inspect {receipt}. No automatic retry, rollback, or deletion was performed.", file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-version", choices=("v1", "v2"), required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--receipt", help="Required for --execute; use state/<operation>.json.")
    parser.add_argument("--execute", action="store_true", help="May create billable resources or change connectivity.")
    args = parser.parse_args()
    try:
        command, params = load_request(args.config, execute=args.execute)
        if not args.execute:
            show({"mode": "PREVIEW_ONLY", "command": command, "parameters": params})
            print("No API call. Not a Terraform plan, compatibility check, or price estimate.")
            return 0
        if not args.receipt:
            raise ValueError("--receipt is required for --execute.")
        with KTCloudG.from_env(args.api_version) as client:
            submit_request(client, command, params, Path(args.receipt))
        return 0
    except (KTCloudError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Stopped locally; submitted cloud jobs were not cancelled.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
