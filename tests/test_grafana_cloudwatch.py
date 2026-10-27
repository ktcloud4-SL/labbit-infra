"""Offline HCL contract; live IAM authorization is a separate verification."""
from pathlib import Path
import unittest

import hcl2
from hcl2.utils import SerializationOptions

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "aws/terraform/environments/seoul/03-data/grafana-cloudwatch.tf"


def blocks(document, kind, typename):
    return {name: body for block in document.get(kind, [])
            for name, body in block.get(typename, {}).items()}


def without_parser_metadata(value):
    if isinstance(value, dict):
        return {k: without_parser_metadata(v) for k, v in value.items() if k != "__is_block__"}
    if isinstance(value, list):
        return [without_parser_metadata(v) for v in value]
    return value


class GrafanaCloudWatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with FILE.open() as stream:
            cls.doc = without_parser_metadata(hcl2.load(stream, serialization_options=SerializationOptions(
                strip_string_quotes=True, with_comments=False)))

    def test_only_four_new_managed_resources(self):
        kinds = [kind for block in self.doc["resource"] for kind in block]
        self.assertCountEqual(kinds, ["aws_iam_role", "aws_iam_policy",
            "aws_iam_role_policy_attachment", "aws_eks_pod_identity_association"])

    def test_trust_exact_cluster_namespace_and_service_account(self):
        trust = blocks(self.doc, "data", "aws_iam_policy_document")["grafana_cloudwatch_trust"]
        self.assertEqual(len(trust["statement"]), 1)
        statement = trust["statement"][0]
        self.assertEqual(set(statement["actions"]), {"sts:AssumeRole", "sts:TagSession"})
        self.assertEqual(statement["principals"], [{"type": "Service", "identifiers": ["pods.eks.amazonaws.com"]}])
        conditions = {c["variable"]: c for c in statement["condition"]}
        self.assertEqual(set(conditions), {"aws:RequestTag/eks-cluster-arn",
            "aws:RequestTag/kubernetes-namespace", "aws:RequestTag/kubernetes-service-account"})
        self.assertTrue(all(c["test"] == "StringEquals" for c in conditions.values()))
        self.assertEqual(conditions["aws:RequestTag/kubernetes-namespace"]["values"], ["observability"])
        self.assertEqual(conditions["aws:RequestTag/kubernetes-service-account"]["values"], ["kube-prometheus-stack-grafana"])
        arn = conditions["aws:RequestTag/eks-cluster-arn"]["values"][0]
        self.assertIn("${data.aws_caller_identity.grafana_cloudwatch.account_id}", arn)
        self.assertTrue(arn.endswith(":cluster/labbit-seoul-cluster"))

    def test_two_read_actions_and_region_only(self):
        policy = blocks(self.doc, "data", "aws_iam_policy_document")["grafana_cloudwatch_metrics"]
        self.assertEqual(len(policy["statement"]), 1)
        statement = policy["statement"][0]
        self.assertEqual(statement["effect"], "Allow")
        self.assertEqual(set(statement["actions"]), {"cloudwatch:GetMetricData", "cloudwatch:ListMetrics"})
        self.assertEqual(statement["resources"], ["*"])
        self.assertEqual(statement["condition"], [{"test": "StringEquals",
            "variable": "aws:RequestedRegion", "values": ["ap-northeast-2"]}])

    def test_association_has_no_shared_role_or_irsa(self):
        association = blocks(self.doc, "resource", "aws_eks_pod_identity_association")["grafana_cloudwatch"]
        self.assertEqual(association["cluster_name"], "labbit-seoul-cluster")
        self.assertEqual(association["namespace"], "observability")
        self.assertEqual(association["service_account"], "kube-prometheus-stack-grafana")
        self.assertEqual(association["role_arn"], "${aws_iam_role.grafana_cloudwatch.arn}")
        self.assertNotIn("disable_session_tags", association)
        self.assertIn("aws_iam_role_policy_attachment.grafana_cloudwatch", str(association["depends_on"]))


if __name__ == "__main__":
    unittest.main()
