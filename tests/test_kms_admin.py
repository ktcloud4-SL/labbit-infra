"""Offline source contracts; these are not AWS authorization/runtime tests."""

from pathlib import Path
import unittest

import hcl2
from hcl2.utils import SerializationOptions


ROOT = Path(__file__).resolve().parents[1]
CLUSTER = ROOT / "aws/terraform/environments/seoul/02-cluster"
OPTIONS = SerializationOptions(strip_string_quotes=True, with_comments=False)


def load(path):
    with path.open() as stream:
        return hcl2.load(stream, serialization_options=OPTIONS)


def blocks(document, kind, resource_type):
    return {name: value for block in document.get(kind, [])
            for name, value in block.get(resource_type, {}).items()}


class KMSAdmin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load(CLUSTER / "kms-admin.tf")
        cls.trust = blocks(cls.doc, "data", "aws_iam_policy_document")["kms_admin_assume"]
        cls.role = blocks(cls.doc, "resource", "aws_iam_role")["eks_kms_admin"]

    def test_group_read_does_not_manage_users_or_group(self):
        group = blocks(self.doc, "data", "aws_iam_group")["kms_admin_team"]
        self.assertEqual(group["group_name"], "infra-admin-group")
        self.assertEqual({key for block in self.doc["resource"] for key in block},
                         {"aws_iam_role"})

    def test_only_explicit_team_arns_can_assume(self):
        self.assertEqual(len(self.trust["statement"]), 1)
        statement = self.trust["statement"][0]
        self.assertEqual(statement["actions"], ["sts:AssumeRole"])
        self.assertEqual(statement["effect"], "Allow")
        principal = statement["principals"][0]
        self.assertEqual(principal["type"], "AWS")
        self.assertEqual(principal["identifiers"], [
            "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:root"
        ])
        conditions = {c["variable"]: c for c in statement["condition"]}
        restriction = conditions["aws:PrincipalArn"]
        self.assertEqual(restriction["test"], "ArnEquals")
        self.assertEqual(restriction["values"],
                         "${sort(data.aws_iam_group.kms_admin_team.users[*].arn)}")

    def test_mfa_is_required_not_optional(self):
        conditions = {c["variable"]: c for c in self.trust["statement"][0]["condition"]}
        self.assertEqual(conditions["aws:MultiFactorAuthPresent"]["test"], "Bool")
        self.assertEqual(conditions["aws:MultiFactorAuthPresent"]["values"], ["true"])

    def test_role_stable_name_limited_session_and_nonempty_team(self):
        self.assertEqual(self.role["name"], "labbit-seoul-kms-admin")
        self.assertEqual(self.role["max_session_duration"], 3600)
        self.assertEqual(self.role["assume_role_policy"],
                         "${data.aws_iam_policy_document.kms_admin_assume.json}")
        preconditions = self.role["lifecycle"][0]["precondition"]
        self.assertEqual(preconditions[0]["condition"],
                         "${length(data.aws_iam_group.kms_admin_team.users) > 0}")

    def test_seoul_sets_admin_role_and_wrapper_forwards(self):
        # Module labels have one level, unlike resource/data type/name pairs.
        caller = next(b["eks_cluster"] for b in load(CLUSTER / "main.tf")["module"]
                      if "eks_cluster" in b)
        self.assertEqual(caller["kms_key_administrators"],
                         ["${aws_iam_role.eks_kms_admin.arn}"])
        wrapper = next(b["eks"] for b in load(ROOT /
            "aws/terraform/modules/eks/main.tf")["module"] if "eks" in b)
        self.assertEqual(wrapper["kms_key_administrators"],
                         "${var.kms_key_administrators}")
        self.assertNotIn("kms_key_owners", wrapper)
        self.assertNotIn("kms_key_enable_default_policy", wrapper)

    def test_existing_other_module_callers_are_unchanged(self):
        variables = load(ROOT / "aws/terraform/modules/eks/variables.tf")
        setting = next(b["kms_key_administrators"] for b in variables["variable"]
                       if "kms_key_administrators" in b)
        self.assertEqual(setting["default"], [])
        self.assertIs(setting["nullable"], False)


if __name__ == "__main__":
    unittest.main()
