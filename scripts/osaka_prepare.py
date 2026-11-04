"""LBT-57 preparation only: allowlisted AWS metadata reads and local input assembly.

No apply/plan/install, no AWS write APIs, no GetSecretValue or Terraform state read.
Generate into an ignored local directory. Metadata/inputs are not deployment approval.
"""
import argparse
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
STAGES = ("prerequisites", "warm-standby", "bootstrap")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def aws_read(profile, region, service, operation, query, *args):
    allowed = {
        ("sts", "get-caller-identity"), ("eks", "describe-cluster"), ("eks", "list-clusters"),
        ("eks", "describe-cluster-versions"), ("rds", "describe-db-instances"),
        ("rds", "describe-orderable-db-instance-options"), ("ec2", "describe-vpcs"),
        ("ec2", "describe-availability-zones"), ("ec2", "describe-instance-type-offerings"),
        ("acm", "list-certificates"), ("wafv2", "list-web-acls"), ("kms", "list-aliases"),
        ("secretsmanager", "list-secrets"), ("s3api", "get-bucket-location"),
        ("s3api", "get-bucket-encryption"), ("s3api", "get-bucket-versioning"),
    }
    if (service, operation) not in allowed:
        raise ValueError("Not an allowlisted metadata read")
    cmd = ["aws", service, operation, "--profile", profile, "--region", region, "--query", query,
           "--output", "json", "--no-cli-pager", "--cli-connect-timeout", "5", "--cli-read-timeout", "15", *args]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if result.returncode:
        raise RuntimeError(f"Metadata read failed: {service} {operation} (exit {result.returncode}); authenticate/check read permission")
    return json.loads(result.stdout)


def inventory_request(config):
    f = config["foundation"]
    return {"account_id": config["account_id"], "region": config["region"], "source_db_identifier": f["source_db_identifier"], "replica_instance_class": f["replica_instance_class"], "cluster_version": f["cluster_version"], "backend": config["backend"]}


def inventory(config):
    p, r = config["profile"], config["region"]
    identity = aws_read(p, r, "sts", "get-caller-identity", "{account_id:Account,principal:Arn}")
    if identity["account_id"] != config["account_id"]:
        raise ValueError("Authenticated account does not match input; stopping before further reads")
    results = {"observed_at": datetime.now(timezone.utc).isoformat(), "request": inventory_request(config), "identity": identity, "checks": {}, "errors": []}
    queries = {
        "source_db": ("ap-northeast-2", "rds", "describe-db-instances", "DBInstances[0].{id:DBInstanceIdentifier,arn:DBInstanceArn,engine:Engine,version:EngineVersion,backup_days:BackupRetentionPeriod,encrypted:StorageEncrypted,multi_az:MultiAZ,status:DBInstanceStatus,kms:KmsKeyId}", ["--db-instance-identifier", config["foundation"]["source_db_identifier"]]),
        "seoul_cluster": ("ap-northeast-2", "eks", "describe-cluster", "cluster.{name:name,version:version,status:status,vpc:resourcesVpcConfig.vpcId}", ["--name", "labbit-seoul-cluster"]),
        "seoul_vpcs": ("ap-northeast-2", "ec2", "describe-vpcs", "Vpcs[].{id:VpcId,cidr:CidrBlock}", []),
        "osaka_vpcs": (r, "ec2", "describe-vpcs", "Vpcs[].{id:VpcId,cidr:CidrBlock}", []),
        "osaka_clusters": (r, "eks", "list-clusters", "clusters", []),
        "osaka_azs": (r, "ec2", "describe-availability-zones", "AvailabilityZones[?State=='available'].{name:ZoneName,id:ZoneId}", []),
        "eks_versions": (r, "eks", "describe-cluster-versions", "clusterVersions[].{version:clusterVersion,status:status}", ["--cluster-versions", config["foundation"]["cluster_version"]]),
        "instance_offerings": (r, "ec2", "describe-instance-type-offerings", "InstanceTypeOfferings[].{type:InstanceType,az:Location}", ["--location-type", "availability-zone", "--filters", "Name=instance-type,Values=t3.medium"]),
        "certificates": (r, "acm", "list-certificates", "CertificateSummaryList[].{arn:CertificateArn,domain:DomainName,status:Status}", []),
        "wafs": (r, "wafv2", "list-web-acls", "WebACLs[].{name:Name,arn:ARN}", ["--scope", "REGIONAL"]),
        "secret_metadata": (r, "secretsmanager", "list-secrets", "SecretList[].{name:Name,arn:ARN,kms:KmsKeyId}", []),
        "key_aliases": (r, "kms", "list-aliases", "Aliases[?starts_with(AliasName,'alias/labbit')].{alias:AliasName,key:TargetKeyId}", []),
        "state_location": ("ap-northeast-2", "s3api", "get-bucket-location", "LocationConstraint", ["--bucket", config["backend"]["bucket"]]),
        "state_encryption": ("ap-northeast-2", "s3api", "get-bucket-encryption", "ServerSideEncryptionConfiguration.Rules[].ApplyServerSideEncryptionByDefault.SSEAlgorithm", ["--bucket", config["backend"]["bucket"]]),
        "state_versioning": ("ap-northeast-2", "s3api", "get-bucket-versioning", "Status", ["--bucket", config["backend"]["bucket"]]),
    }
    for key, (region, service, operation, query, extra) in queries.items():
        try:
            results["checks"][key] = aws_read(p, region, service, operation, query, *extra)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            results["errors"].append({"check": key, "reason": str(error)})
    source = results["checks"].get("source_db")
    if source:
        try:
            results["checks"]["replica_offerings"] = aws_read(p, r, "rds", "describe-orderable-db-instance-options", "OrderableDBInstanceOptions[].{class:DBInstanceClass,version:EngineVersion,replica:ReadReplicaCapable,encrypted:SupportsStorageEncryption,storage:StorageType,azs:AvailabilityZones[].Name}", "--engine", source["engine"], "--engine-version", source["version"], "--db-instance-class", config["foundation"]["replica_instance_class"])
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            results["errors"].append({"check": "replica_offerings", "reason": str(error)})
    return results


def blockers(config, observed=None):
    errors = []
    f = config["foundation"]
    if config.get("region") != "ap-northeast-3":
        errors.append("Wrong resource region")
    if config["backend"] != {"bucket": "labbit-tfstate-ktcloud4-sl", "region": "ap-northeast-2"}:
        errors.append("State backend differs from reviewed team backend")
    if not f.get("whitelist_ips"):
        errors.append("Provide approved EKS API IPv4 allowlist")
    for value in f.get("whitelist_ips", []):
        try:
            if ipaddress.ip_network(value).version != 4 or ipaddress.ip_network(value).prefixlen == 0:
                errors.append("EKS API allowlist cannot be global/IPv6")
        except ValueError:
            errors.append("Malformed EKS API allowlist")
    try:
        if sum(ipaddress.ip_network(c).num_addresses for c in f.get("whitelist_ips", [])) >= 2 ** 32:
            errors.append("Combined EKS API allowlist has an Internet-sized address budget")
    except ValueError:
        pass  # Already reported malformed CIDRs above.
    mode = config.get("waf_mode", "count")
    if mode not in ("count", "block"):
        errors.append("Invalid WAF mode")
    if mode == "block" and not config.get("waf_enforcement_approval_reference", "").strip():
        errors.append("WAF Block requires a separate approval reference")
    if f.get("backend_namespace") in ("default", "kube-system", "kube-public", "kube-node-lease", "argocd", "istio-system"):
        errors.append("Backend requires a dedicated application namespace")
    for key, value in config.get("approvals", {}).items():
        if value is not True:
            errors.append(f"Decision pending: {key}")
    if set(config.get("approvals", {})) != {"source_backup_change", "capacity_and_budget", "network_and_access", "identity_and_dns"}:
        errors.append("Missing approval categories")
    network = ipaddress.ip_network(f["network"]["cidr"])
    existing = list(config.get("external_network_cidrs", []))
    if observed:
        if observed.get("request") != inventory_request(config):
            errors.append("Inventory requested inputs differ from current config; refresh metadata")
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(observed["observed_at"])).total_seconds()
            if age < -300 or age > 3600:
                errors.append("Inventory is stale/future-dated; refresh read-only metadata within 1 hour")
        except (KeyError, ValueError, TypeError):
            errors.append("Inventory observation time missing/invalid")
        if observed["identity"]["account_id"] != config["account_id"]:
            errors.append("Inventory account mismatch")
        checks = observed["checks"]
        if observed.get("errors"):
            errors.append("Inventory has failed reads; not a PASS")
        source = checks.get("source_db", {})
        expected_source_arn = f'arn:aws:rds:ap-northeast-2:{config["account_id"]}:db:{f["source_db_identifier"]}'
        if source.get("id") != f["source_db_identifier"] or source.get("arn") != expected_source_arn:
            errors.append("Inventory source DB identifier/account/region mismatch")
        if not source.get("backup_days", 0):
            errors.append("Seoul source automated backups disabled; replica creation blocked")
        if not source.get("encrypted") or source.get("engine") != "postgres":
            errors.append("Source must be encrypted PostgreSQL")
        existing += [v["cidr"] for key in ("seoul_vpcs", "osaka_vpcs") for v in checks.get(key, [])]
        if checks.get("state_location") != config["backend"]["region"] or checks.get("state_versioning") != "Enabled" or not checks.get("state_encryption"):
            errors.append("State bucket location/encryption/versioning not verified")
        if not any(v["version"] == f["cluster_version"] and v["status"] == "STANDARD_SUPPORT" for v in checks.get("eks_versions", [])):
            errors.append("Requested Osaka EKS version not in standard-support metadata")
        if not any(x["replica"] and x["encrypted"] and x["class"] == f["replica_instance_class"] and x["version"] == source.get("version") for x in checks.get("replica_offerings", [])):
            errors.append("Encrypted replica class/version offering unverified")
        if not set(f["network"]["azs"]).issubset({z["name"] for z in checks.get("osaka_azs", [])}):
            errors.append("Osaka AZ unavailable")
    for cidr in existing:
        if network.overlaps(ipaddress.ip_network(cidr)):
            errors.append("Osaka CIDR overlaps existing/customer network")
    return errors


def stage_output(path):
    value = load(path)
    # Accept only a specific non-secret output object, never a complete state/output dump.
    if "resources" in value or "serial" in value or "sensitive" in value:
        raise ValueError("Supply only terraform output -json delivery_handoff, never state/all outputs")
    return value


def assemble(config, destination, prerequisite=None, foundation=None):
    dest = Path(destination).resolve()
    local_root = (ROOT / ".local/osaka").resolve()
    if dest != local_root and local_root not in dest.parents:
        raise ValueError("Generate only under ignored .local/osaka/")
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("Output directory is not empty; preserve the previous review package")
    pending = blockers(config)
    files = {"prerequisites.tfvars.json": {"account_id": config["account_id"], "bootstrap_trusted_principals": config["trusted_principals"], "hostname": config["hostname"], "waf_mode": config.get("waf_mode", "count"), "waf_enforcement_approval_reference": config.get("waf_enforcement_approval_reference", "")}, "source-backup.tfvars.json": {"source_backup_retention_days": 7}}
    f = config["foundation"].copy()
    f["account_id"] = config["account_id"]
    if prerequisite:
        p = stage_output(prerequisite)
        if p["account_id"] != config["account_id"]:
            raise ValueError("Prerequisite output account mismatch")
        role = p["cluster_admin_role_arn"]
        if not role.startswith(f'arn:aws:iam::{config["account_id"]}:role/'):
            raise ValueError("Invalid bootstrap role account")
        for key in ("replica_kms_key_arn", "backend_secret_kms_key_arn", "backend_secret_arn"):
            if p[key].split(":")[3:5] != ["ap-northeast-3", config["account_id"]]:
                raise ValueError("Prerequisite ARN region/account mismatch")
            f[key] = p[key]
        f["kms_key_administrators"] = [role]
        if f["replica_kms_key_arn"] == f["backend_secret_kms_key_arn"]:
            raise ValueError("RDS replica and Backend Secret must use distinct KMS keys")
        f["cluster_admin_role_arns"] = [role]
        files["warm-standby.tfvars.json"] = f
        if foundation:
            h = stage_output(foundation)
            expected = {"cluster_name": f'{f["name"]}-cluster', "region": "ap-northeast-3", "namespace": f["backend_namespace"], "service_account": f["backend_service_account"], "backend_secret_arn": p["backend_secret_arn"]}
            if any(h.get(k) != v for k, v in expected.items()):
                raise ValueError("Foundation handoff does not match reviewed account/cluster/Secret/SA contract")
            if not re.fullmatch(r"https://[A-Za-z0-9.-]+\.ap-northeast-3\.eks\.amazonaws\.com", h["cluster_endpoint"]):
                raise ValueError("Wrong cluster endpoint")
            bootstrap = {"account_id": config["account_id"], "bootstrap_role_arn": role, "cluster_name": h["cluster_name"], "cluster_endpoint": h["cluster_endpoint"], "cluster_ca_data": h["cluster_ca_data"], "vpc_id": h["vpc_id"], "backend_namespace": h["namespace"], "backend_service_account": h["service_account"], "backend_secret_arn": h["backend_secret_arn"], "alb_entry": None}
            files["bootstrap.tfvars.json"] = bootstrap
    elif foundation:
        raise ValueError("Prerequisite references required before consuming foundation")
    else:
        pending.append("Prerequisites not yet created; foundation/bootstrap inputs await real outputs")
    files["review-status.json"] = {"deployment_authorized": False, "decisions": pending, "note": "Local assembly only. No init/plan/apply executed. References and approvals must be rechecked before use."}
    import tempfile
    import shutil
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".assembling-", dir=dest.parent))
    try:
        for name, value in files.items():
            write(staging / name, value)
        for stage in STAGES:
            (staging / f"{stage}.backend.hcl").write_text(f'bucket = "{config["backend"]["bucket"]}"\nregion = "{config["backend"]["region"]}"\nkey = "osaka/{stage}/terraform.tfstate"\nencrypt = true\nuse_lockfile = true\n', encoding="utf-8")
        if dest.exists():
            dest.rmdir()
        staging.rename(dest)
    finally:
        if staging.exists():
            if staging.resolve().parent != dest.parent.resolve():
                raise ValueError("Staging cleanup escaped the validated output parent")
            shutil.rmtree(staging)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inventory", "check", "assemble"])
    parser.add_argument("--config", required=True)
    parser.add_argument("--output")
    parser.add_argument("--inventory")
    parser.add_argument("--prerequisite-output")
    parser.add_argument("--foundation-output")
    args = parser.parse_args()
    config = load(args.config)
    if args.command == "inventory":
        result = inventory(config)
        if args.output:
            write(args.output, result)
        print(json.dumps({"read_only": True, "failed_reads": len(result["errors"]), "observed_at": result["observed_at"]}))
        return 1 if result["errors"] else 0
    if args.command == "check":
        observed = load(args.inventory) if args.inventory else None
        if not isinstance(observed, dict) or not observed:
            findings = blockers(config) + ["Provide a non-empty AWS inventory via --inventory; run inventory first"]
        else:
            findings = blockers(config, observed)
        print(json.dumps({"deployment_authorized": False, "blockers": findings}, ensure_ascii=False, indent=2))
        return 1 if findings else 0
    if not args.output:
        parser.error("assemble requires --output")
    print(f"Local review package: {assemble(config, args.output, args.prerequisite_output, args.foundation_output)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        print(f"Preparation stopped: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(2)
