"""Inspect actual compiled RDS resources in Mock plans; never print plan/secret values."""
import json
from pathlib import Path
import subprocess
import sys


def verify(events, candidate):
    plans = {e["@testrun"]: e["test_plan"] for e in events if e.get("type") == "test_plan"}
    checks = []
    for name in ("existing_defaults_preserved", "reviewed_synthetic_candidate", "cleanup_keeps_backups_and_final_snapshot", "normal_root_attachment", "quarantine_root_attachment"):
        resources = plans[name]["resource_changes"]
        dbs = [r["change"]["after"] for r in resources if r["type"] == "aws_db_instance" and r["mode"] == "managed"]
        assert len(dbs) == 1, f"{name}: require exactly one RDS source"
        db = dbs[0]
        assert db["identifier"] == "labbit-seoul-rds"
        assert db["instance_class"] == "db.t3.micro"
        assert db["multi_az"] and db["storage_encrypted"] and not db["publicly_accessible"]
        assert not db["manage_master_user_password"], "Managed master credentials cannot be used for this replica source"
        if name == "reviewed_synthetic_candidate":
            assert candidate["source_dr_enabled"] is True
            assert db["engine_version"] == candidate["source_engine_version"] == "16.15"
            assert db["storage_type"] == candidate["source_storage_type"] == "gp3"
            assert db["backup_retention_period"] == candidate["source_backup_retention_days"] == 7
            assert db["deletion_protection"] and not db["skip_final_snapshot"]
            assert db["final_snapshot_identifier"] == f"{candidate['source_final_snapshot_prefix']}-labbit-seoul-rds-aabbccdd"
            assert not db["auto_minor_version_upgrade"]
        elif name == "cleanup_keeps_backups_and_final_snapshot":
            assert not db["deletion_protection"] and not db["skip_final_snapshot"]
            assert db["engine_version"] == "16.15" and db["backup_retention_period"] == 7 and db["storage_type"] == "gp3"
            assert not db["auto_minor_version_upgrade"]
        elif name == "existing_defaults_preserved":
            assert db["engine_version"] == "16.9" and db["backup_retention_period"] == 0
            assert not db["deletion_protection"] and db["skip_final_snapshot"] and db["auto_minor_version_upgrade"]
        else:
            expected = "sg-33333333" if name == "quarantine_root_attachment" else "sg-11111111"
            assert db["vpc_security_group_ids"] == [expected], "The actual RDS must attach only the selected fence SG"
            egress = [r["change"]["after"] for r in resources if r["address"] == "aws_vpc_security_group_egress_rule.management_db"]
            assert len(egress) == 1 and egress[0]["referenced_security_group_id"] == expected
            assert egress[0]["from_port"] == egress[0]["to_port"] == 5432
        checks.append(name)
    return checks


def verify_management(events, candidate):
    """Inspect compiled EC2/IAM/SSM/RDS attachment, not only resource names."""
    plans = {e["@testrun"]: e["test_plan"] for e in events if e.get("type") == "test_plan"}
    checks = []
    for name in ("disabled_creates_no_management_compute_or_iam", "private_ssm_host_without_public_or_ssh_access",
                 "reviewed_management_source_candidate", "forwarding_is_fixed_to_source_rds_with_no_shell_or_host_parameter",
                 "quarantine_keeps_only_management_access_and_tracks_db_egress"):
        rows = [r for r in plans[name]["resource_changes"] if r["mode"] == "managed"]
        resources = {r["address"]: r["change"]["after"] for r in rows}
        instances = [r["change"]["after"] for r in rows if r["type"] == "aws_instance"]
        if name == "disabled_creates_no_management_compute_or_iam":
            assert not instances
            checks.append(name)
            continue
        assert len(instances) == 1
        host = instances[0]
        assert not host["associate_public_ip_address"] and host["subnet_id"] == "subnet-11111111"
        assert host["instance_type"] == "t3.micro" and host["key_name"] == ""
        assert set(host["vpc_security_group_ids"]) == {"sg-22222222", "sg-55555555"}
        assert host["metadata_options"][0]["http_tokens"] == "required"
        assert host["root_block_device"][0]["encrypted"] and host["root_block_device"][0]["volume_size"] == 8
        assert not any(r["type"] in {"aws_vpc_endpoint", "aws_nat_gateway", "aws_eks_node_group"} for r in rows)
        egress = resources["aws_vpc_security_group_egress_rule.management_db"]
        expected = "sg-33333333" if name.startswith("quarantine_") else "sg-11111111"
        assert egress["referenced_security_group_id"] == expected
        db = next(r["change"]["after"] for r in rows if r["type"] == "aws_db_instance")
        assert db["vpc_security_group_ids"] == [expected]
        if name.startswith("quarantine_"):
            fence = resources["module.db_network_fence.aws_security_group.quarantine[0]"]
            assert len(fence["ingress"]) == 1 and fence["ingress"][0]["security_groups"] == ["sg-22222222"]
        if name == "reviewed_management_source_candidate":
            assert candidate["db_management_enabled"] and candidate["db_management_termination_protection"]
            assert candidate["db_management_ami_id"] is None  # discovery candidate; freeze real AMI before re-plan
            assert db["engine_version"] == candidate["source_engine_version"]
            assert db["backup_retention_period"] == candidate["source_backup_retention_days"]
            assert db["storage_type"] == candidate["source_storage_type"]
            assert db["deletion_protection"] and not db["skip_final_snapshot"]
        document = json.loads(resources["aws_ssm_document.db_management_forward[0]"]["content"])
        assert document["sessionType"] == "Port" and "parameters" not in document
        assert document["properties"] == {"type": "LocalPortForwarding", "host": "labbit-seoul-rds.fixture.ap-northeast-2.rds.amazonaws.com",
                                           "portNumber": "5432", "localPortNumber": "15432"}
        policy = json.loads(resources["aws_iam_policy.db_management_operator[0]"]["policy"])
        start = policy["Statement"][0]
        assert start["Action"] == ["ssm:StartSession"]
        assert start["Condition"]["BoolIfExists"]["ssm:SessionDocumentAccessCheck"] == "true"
        assert set(start["Resource"]) == {host["arn"], resources["aws_ssm_document.db_management_forward[0]"]["arn"]}
        assert policy["Statement"][2]["Resource"].endswith(":session/${aws:username}-*")
        attachments = [r["change"]["after"] for r in rows if r["address"].startswith("aws_iam_role_policy_attachment.db_management_")]
        assert len(attachments) == 1 and attachments[0]["policy_arn"].endswith("/AmazonSSMManagedInstanceCore")
        checks.append(name)
    return checks


def main():
    repo = Path(__file__).resolve().parents[1]
    root = repo / "aws/terraform/environments/seoul/03-data"
    result = subprocess.run(["terraform", f"-chdir={root}", "test", "-json", "-verbose"], capture_output=True, text=True, encoding="utf-8")
    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    summaries = [e["test_summary"] for e in events if e.get("type") == "test_summary"]
    if result.returncode or len(summaries) != 1:
        print(json.dumps({"status": "FAIL", "terraform_exit": result.returncode, "summary": summaries}))
        return 1
    candidate = json.loads((root / "dr-source.example.json").read_text(encoding="utf-8"))
    checks = verify(events, candidate)
    management = verify_management(events, candidate)
    print(json.dumps({"status": "PASS", "kind": "MOCK_PLAN_ONLY", "summary": summaries[0], "compiled_rds_contracts": checks,
                      "compiled_management_contracts": management,
                      "diagnostics": [{"severity": e["diagnostic"]["severity"], "summary": e["diagnostic"]["summary"]} for e in events if e.get("type") == "diagnostic"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
