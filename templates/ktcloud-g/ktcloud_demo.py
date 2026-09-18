"""조회와 VM 1대 생성 예제. --execute 없이는 생성하지 않습니다."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ktcloud_g import KTCloudError, KTCloudG, JobFailed, normalize_parameters

ALLOWED_VM_KEYS = {
    "zoneid", "templateid", "serviceofferingid", "name", "displayname",
    "diskofferingid", "productcode", "usageplantype", "networkids", "keypair", "group",
}


def show(data: Any) -> None:
    """호출부에서 선택한 비밀값 없는 필드만 표시합니다."""
    print(json.dumps(data, ensure_ascii=False, indent=2))


def choose_fields(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> list[dict[str, Any]]:
    return [{key: row[key] for key in fields if key in row} for row in rows]


def load_vm_config(filename: str) -> dict[str, Any]:
    config = json.loads(Path(filename).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("VM 설정 파일은 JSON object여야 합니다.")
    unknown = set(config) - ALLOWED_VM_KEYS
    if unknown:
        raise ValueError(f"예제에서 허용하지 않은 VM 필드: {', '.join(sorted(unknown))}")
    for key in ("zoneid", "templateid", "serviceofferingid", "name"):
        if not isinstance(config.get(key), str) or not config[key].strip():
            raise ValueError(f"{key}: 비어 있지 않은 문자열이 필요합니다.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,62}", config["name"]):
        raise ValueError("예제 VM name은 영문자로 시작하는 영숫자·하이픈, 최대 63자로 사용하세요.")
    normalize_parameters(config)
    return config


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def update_receipt(path: Path, data: dict[str, Any]) -> None:
    """기록 갱신 중 파일 일부만 남는 위험을 줄이는 atomic replace."""
    fd, temporary = tempfile.mkstemp(prefix=".receipt-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def submit_vm(client: KTCloudG, config: dict[str, Any], receipt: Path) -> None:
    """한 번만 제출합니다. 영수증은 Terraform state/원격 idempotency key가 아닙니다."""
    receipt.parent.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "command": "deployVirtualMachine", "endpoint": client.endpoint,
        "request": config, "status": "SUBMITTING", "started_at": now(),
    }
    try:
        # 같은 파일로 재실행하면 요청 전에 차단합니다. 다른 파일명으로는 중복을 막지 못합니다.
        fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise ValueError(
            f"{receipt} 기록이 이미 있습니다. Job/자원을 확인하세요. "
            "기록을 지워서 무작정 생성 요청을 반복하지 마세요."
        ) from None
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())

    print(f"생성 요청 기록: {receipt}", flush=True)
    try:
        accepted = client.call("deployVirtualMachine", **config)
        record.update({
            "status": "ACCEPTED", "job_id": accepted.get("jobid"),
            "vm_id": accepted.get("id"), "root_volume_id": accepted.get("rootid"),
        })
        update_receipt(receipt, record)
        print(f"jobid={record['job_id']}, vm_id={record['vm_id']}", flush=True)
        if not record["job_id"]:
            raise KTCloudError("생성 응답에 jobid가 없습니다. 콘솔에서 확인하세요.")
        result = client.wait_job(str(record["job_id"]))
        vm = result.get("virtualmachine", {})
        if isinstance(vm, dict):
            record["vm_id"] = vm.get("id", record.get("vm_id"))
        record.update({"status": "SUCCEEDED", "finished_at": now()})
        update_receipt(receipt, record)
        # VM 응답에는 초기 비밀번호 등도 있을 수 있으므로 전체 응답을 출력하지 않습니다.
        show({"job_id": record["job_id"], "vm_id": record["vm_id"], "status": record["status"]})
        print("VM 생성 Job이 성공했습니다. SSH·OS 초기화·Kubernetes 준비 완료를 뜻하지는 않습니다.")
    except BaseException as exc:
        record["status"] = "FAILED" if isinstance(exc, JobFailed) else "UNKNOWN"
        record["last_checked_at"] = now()
        update_receipt(receipt, record)
        print(f"결과 확인 필요: {receipt} (자동 재전송·자동 삭제는 하지 않았습니다.)", file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-version", choices=("v1", "v2"), required=True,
                        help="Zone에 맞는 server API 버전을 명시하세요.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("zones", help="사용 가능한 Zone 조회")
    products = sub.add_parser("products", help="Zone의 상품·이미지·사양 조합 조회")
    products.add_argument("--zone-id", required=True)
    vms = sub.add_parser("vms", help="기존 VM 조회")
    vms.add_argument("--zone-id", required=True)
    vms.add_argument("--vm-id")
    ips = sub.add_parser("public-ips", help="기존 공인 IP 조회 (할당하지 않음)")
    ips.add_argument("--zone-id", required=True)
    create = sub.add_parser("create-vm", help="기본값은 요청 미리보기")
    create.add_argument("--config", required=True)
    create.add_argument("--receipt", default="state/vm-01.json")
    create.add_argument("--execute", action="store_true", help="실제로 VM을 생성합니다. 과금 가능")
    job = sub.add_parser("job", help="기존 비동기 Job 상태 재조회 (생성 안 함)")
    job.add_argument("--job-id", required=True)
    args = parser.parse_args()
    try:
        config = load_vm_config(args.config) if args.action == "create-vm" else None
        if config is not None and not args.execute:
            show({"mode": "PREVIEW_ONLY", "command": "deployVirtualMachine", "parameters": config})
            print("요청하지 않았습니다. 현재 자원 비교·API 검증·견적 기능은 아닙니다.")
            print("값을 확인한 후 --execute를 붙이면 과금 가능한 VM이 실제 생성됩니다.")
            return 0
        if config is not None and any("<" in str(x) or ">" in str(x) for x in config.values()):
            raise ValueError("설정의 <...> 자리표시자를 실제 조회한 값으로 바꾸세요.")
        with KTCloudG.from_env(args.api_version) as client:
            if args.action == "zones":
                result = client.call("listZones")
                show(choose_fields(result.get("zone", []), ("id", "name", "allocationstate")))
            elif args.action == "products":
                result = client.call("listAvailableProductTypes", zoneid=args.zone_id)
                show(choose_fields(result.get("producttypes", []), (
                    "productid", "product", "productstate", "zoneid", "zonedesc",
                    "templateid", "templatedesc", "serviceofferingid", "serviceofferingdesc",
                    "diskofferingid", "diskofferingdesc",
                )))
            elif args.action == "vms":
                result = client.call("listVirtualMachines", zoneid=args.zone_id, id=args.vm_id)
                show(choose_fields(result.get("virtualmachine", []), (
                    "id", "name", "displayname", "state", "zoneid", "templateid", "serviceofferingid",
                )))
            elif args.action == "public-ips":
                result = client.call("listPublicIpAddresses", zoneid=args.zone_id)
                show(choose_fields(result.get("publicipaddress", []), (
                    "id", "ipaddress", "zoneid", "state", "associatednetworkid",
                )))
            elif args.action == "create-vm":
                assert config is not None
                submit_vm(client, config, Path(args.receipt))
            elif args.action == "job":
                result = client.call("queryAsyncJobResult", jobid=args.job_id)
                show({key: result[key] for key in (
                    "jobid", "jobstatus", "jobresultcode", "jobinstanceid", "cmd"
                ) if key in result})
        return 0
    except (KTCloudError, ValueError, OSError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("중단했습니다. 이미 제출한 생성 작업은 취소되지 않습니다.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
