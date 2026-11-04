import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("osaka_prepare", Path(__file__).resolve().parents[1] / "osaka_prepare.py")
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.config = prepare.load(prepare.ROOT / "aws/terraform/environments/osaka/preflight/deployment.example.json")
        self.config["account_id"] = "111111111111"
        self.config["trusted_principals"] = ["arn:aws:iam::111111111111:user/fixture"]
        self.prerequisite = {
            "account_id": "111111111111", "cluster_admin_role_arn": "arn:aws:iam::111111111111:role/admin",
            "replica_kms_key_arn": "arn:aws:kms:ap-northeast-3:111111111111:key/fixture",
            "backend_secret_kms_key_arn": "arn:aws:kms:ap-northeast-3:111111111111:key/fixture-secret",
            "backend_secret_arn": "arn:aws:secretsmanager:ap-northeast-3:111111111111:secret:fixture-abcdef",
        }
        self.handoff = {"cluster_name": "labbit-osaka-cluster", "region": "ap-northeast-3", "namespace": "labbit", "service_account": "backend", "backend_secret_arn": self.prerequisite["backend_secret_arn"], "cluster_endpoint": "https://fixture.ap-northeast-3.eks.amazonaws.com", "cluster_ca_data": "fixture", "vpc_id": "vpc-0123456789abcdef0"}

    def test_aws_write_and_secret_value_apis_are_rejected(self):
        for service, operation in (("rds", "modify-db-instance"), ("secretsmanager", "get-secret-value"), ("eks", "create-cluster")):
            with self.subTest(operation=operation), patch.object(prepare.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    prepare.aws_read("fixture", "ap-northeast-3", service, operation, "@")
                run.assert_not_called()

    def test_foreign_authenticated_account_stops_inventory(self):
        with patch.object(prepare, "aws_read", return_value={"account_id": "222222222222", "principal": "fixture"}) as read:
            with self.assertRaises(ValueError):
                prepare.inventory(self.config)
            self.assertEqual(read.call_count, 1)

    def test_proposal_missing_approval_is_not_pass(self):
        findings = prepare.blockers(self.config)
        self.assertIn("Provide approved EKS API IPv4 allowlist", findings)
        self.assertEqual(sum(x.startswith("Decision pending") for x in findings), 4)

    def test_check_requires_nonempty_inventory_even_with_approved_config(self):
        self.config["foundation"]["whitelist_ips"] = ["192.0.2.1/32"]
        self.config["approvals"] = {key: True for key in self.config["approvals"]}
        f = self.config["foundation"]
        valid = {
            "observed_at": prepare.datetime.now(prepare.timezone.utc).isoformat(),
            "request": prepare.inventory_request(self.config),
            "identity": {"account_id": self.config["account_id"]}, "errors": [],
            "checks": {
                "source_db": {"id": f["source_db_identifier"],
                              "arn": f'arn:aws:rds:ap-northeast-2:{self.config["account_id"]}:db:{f["source_db_identifier"]}',
                              "backup_days": 7, "encrypted": True, "engine": "postgres", "version": "16.15"},
                "state_location": self.config["backend"]["region"],
                "state_versioning": "Enabled", "state_encryption": ["AES256"],
                "eks_versions": [{"version": f["cluster_version"], "status": "STANDARD_SUPPORT"}],
                "replica_offerings": [{"class": f["replica_instance_class"], "version": "16.15", "replica": True, "encrypted": True}],
                "osaka_azs": [{"name": name} for name in f["network"]["azs"]],
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            config_path, inventory_path = Path(tmp) / "config.json", Path(tmp) / "inventory.json"
            prepare.write(config_path, self.config)
            cases = [("omitted", None), ("empty_object", {}), ("null", None),
                     ("empty_list", []), ("empty_string", ""), ("valid", valid)]
            for name, value in cases:
                with self.subTest(inventory=name):
                    command = [sys.executable, str(prepare.ROOT / "scripts/osaka_prepare.py"), "check", "--config", str(config_path)]
                    if name != "omitted":
                        prepare.write(inventory_path, value)
                        command += ["--inventory", str(inventory_path)]
                    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=15)
                    self.assertEqual(result.returncode, 0 if name == "valid" else 1, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertIs(report["deployment_authorized"], False)
                    if name == "valid":
                        self.assertEqual(report["blockers"], [])
                    else:
                        self.assertTrue(any("non-empty AWS inventory" in item for item in report["blockers"]))

    def test_customer_overlap_is_rejected(self):
        self.config["external_network_cidrs"] = ["10.20.8.0/24"]
        self.assertIn("Osaka CIDR overlaps existing/customer network", prepare.blockers(self.config))

    def test_global_api_allowlist_is_rejected(self):
        self.config["foundation"]["whitelist_ips"] = ["0.0.0.0/0"]
        self.assertIn("EKS API allowlist cannot be global/IPv6", prepare.blockers(self.config))

    def test_split_global_api_allowlist_is_rejected(self):
        self.config["foundation"]["whitelist_ips"] = ["0.0.0.0/1", "128.0.0.0/1"]
        self.assertIn("Combined EKS API allowlist has an Internet-sized address budget", prepare.blockers(self.config))

    def test_block_mode_requires_separate_approval_reference(self):
        self.config["waf_mode"] = "block"
        self.assertTrue(any("WAF" in item and "approval" in item for item in prepare.blockers(self.config)))
        self.config["waf_enforcement_approval_reference"] = "fixture-security-decision"
        with tempfile.TemporaryDirectory() as tmp:
            dest = self.assemble(tmp)
            self.assertEqual(prepare.load(dest / "prerequisites.tfvars.json")["waf_enforcement_approval_reference"], "fixture-security-decision")
            self.assertIs(prepare.load(dest / "review-status.json")["deployment_authorized"], False)

    def test_omitted_waf_mode_defaults_to_count(self):
        self.config.pop("waf_mode", None)
        with tempfile.TemporaryDirectory() as tmp:
            dest = self.assemble(tmp)
            self.assertEqual(prepare.load(dest / "prerequisites.tfvars.json")["waf_mode"], "count")

    def test_rds_key_cannot_be_reused_for_backend_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = copy.deepcopy(self.prerequisite)
            p["backend_secret_kms_key_arn"] = p["replica_kms_key_arn"]
            with self.assertRaises(ValueError):
                self.assemble(tmp, prerequisite=p)
            self.assertFalse((Path(tmp) / ".local/osaka/package").exists())

    def test_reserved_backend_namespace_is_rejected(self):
        self.config["foundation"]["backend_namespace"] = "kube-public"
        self.assertTrue(any("namespace" in item for item in prepare.blockers(self.config)))

    def test_live_zero_backup_and_failed_reads_remain_blockers(self):
        inv = {"identity": {"account_id": "111111111111"}, "checks": {"source_db": {"backup_days": 0, "encrypted": True, "engine": "postgres"}}, "errors": [{"check": "example"}]}
        findings = prepare.blockers(self.config, inv)
        self.assertIn("Seoul source automated backups disabled; replica creation blocked", findings)
        self.assertIn("Inventory has failed reads; not a PASS", findings)

    def test_full_state_file_is_not_a_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            prepare.write(path, {"resources": []})
            with self.assertRaises(ValueError):
                prepare.stage_output(path)

    def test_wrong_db_or_region_inventory_is_rejected(self):
        inv = {"observed_at": prepare.datetime.now(prepare.timezone.utc).isoformat(), "identity": {"account_id": "111111111111"}, "checks": {"source_db": {"id": "other-db", "arn": "arn:aws:rds:ap-northeast-3:111111111111:db:other-db", "backup_days": 7, "encrypted": True, "engine": "postgres"}}, "errors": []}
        self.assertIn("Inventory source DB identifier/account/region mismatch", prepare.blockers(self.config, inv))

    def test_old_inventory_cannot_claim_current_readiness(self):
        inv = {"observed_at": "2020-01-01T00:00:00+00:00", "identity": {"account_id": "111111111111"}, "checks": {}, "errors": []}
        self.assertTrue(any("stale" in item for item in prepare.blockers(self.config, inv)))

    def test_changed_replica_request_invalidates_old_inventory(self):
        inv = {"request": prepare.inventory_request(self.config), "observed_at": prepare.datetime.now(prepare.timezone.utc).isoformat(), "identity": {"account_id": "111111111111"}, "checks": {}, "errors": []}
        self.config["foundation"]["replica_instance_class"] = "db.t3.small"
        self.assertIn("Inventory requested inputs differ from current config; refresh metadata", prepare.blockers(self.config, inv))

    def assemble(self, tmp, handoff=None, prerequisite=None):
        root = Path(tmp)
        p, f = root / "p.json", root / "f.json"
        prepare.write(p, prerequisite or self.prerequisite)
        prepare.write(f, handoff or self.handoff)
        with patch.object(prepare, "ROOT", root):
            return prepare.assemble(self.config, root / ".local/osaka/package", p, f)

    def test_generated_stages_keep_exact_identity_and_state_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = self.assemble(tmp)
            foundation = prepare.load(dest / "warm-standby.tfvars.json")
            bootstrap = prepare.load(dest / "bootstrap.tfvars.json")
            self.assertEqual(foundation["backend_service_account"], "backend")
            self.assertEqual(bootstrap["backend_service_account"], "backend")
            self.assertEqual(foundation["cluster_admin_role_arns"], [bootstrap["bootstrap_role_arn"]])
            self.assertEqual(foundation["backend_secret_arn"], bootstrap["backend_secret_arn"])
            self.assertIsNone(bootstrap["alb_entry"])
            self.assertIs(prepare.load(dest / "review-status.json")["deployment_authorized"], False)
            for stage in prepare.STAGES:
                self.assertIn(f'key = "osaka/{stage}/terraform.tfstate"', (dest / f"{stage}.backend.hcl").read_text())

    def test_service_account_mismatch_rejects_bootstrap_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            handoff = copy.deepcopy(self.handoff)
            handoff["service_account"] = "osaka-backend"
            with self.assertRaises(ValueError):
                self.assemble(tmp, handoff=handoff)
            self.assertFalse((Path(tmp) / ".local/osaka/package").exists())
            self.assertTrue(self.assemble(tmp).exists())

    def test_foreign_prerequisite_rejects_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = copy.deepcopy(self.prerequisite)
            p["replica_kms_key_arn"] = "arn:aws:kms:ap-northeast-2:222222222222:key/fixture"
            with self.assertRaises(ValueError):
                self.assemble(tmp, prerequisite=p)

    def test_existing_package_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assemble(tmp)
            with self.assertRaises(ValueError):
                self.assemble(tmp)

    def test_output_outside_ignored_workspace_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(prepare, "ROOT", Path(tmp)):
            with self.assertRaises(ValueError):
                prepare.assemble(self.config, Path(tmp) / "unsafe")


if __name__ == "__main__":
    unittest.main()
