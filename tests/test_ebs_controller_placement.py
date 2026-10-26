"""Offline contracts only: no Kubernetes/AWS calls or Terraform state access."""

import json
from pathlib import Path
import unittest

import hcl2
from hcl2.utils import SerializationOptions


ROOT = Path(__file__).resolve().parents[1]
CLUSTER = ROOT / "aws/terraform/environments/seoul/02-cluster"
MODULE = ROOT / "aws/terraform/modules/eks"
CONFIG = CLUSTER / "addon-values/ebs-csi-controller.json"
OPTIONS = SerializationOptions(strip_string_quotes=True, with_comments=False)


def load(path):
    with path.open() as stream:
        return hcl2.load(stream, serialization_options=OPTIONS)


def module(document, name):
    return next(block[name] for block in document["module"] if name in block)


class EBSControllerPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads(CONFIG.read_text())
        cls.controller = cls.config["controller"]

    def test_only_controller_is_configured(self):
        self.assertEqual(set(self.config), {"controller"})
        self.assertEqual(set(self.controller), {"replicaCount", "nodeSelector", "affinity"})

    def test_two_linux_platform_controllers(self):
        self.assertEqual(self.controller["replicaCount"], 2)
        self.assertEqual(self.controller["nodeSelector"], {
            "kubernetes.io/os": "linux", "labbit.io/node-role": "platform"})

    def test_replicas_must_use_distinct_nodes(self):
        anti = self.controller["affinity"]["podAntiAffinity"]
        self.assertEqual(set(anti), {"requiredDuringSchedulingIgnoredDuringExecution"})
        self.assertEqual(anti["requiredDuringSchedulingIgnoredDuringExecution"], [{
            "labelSelector": {"matchLabels": {"app": "ebs-csi-controller"}},
            "topologyKey": "kubernetes.io/hostname"}])

    def test_existing_compute_type_preference_is_preserved(self):
        self.assertEqual(self.controller["affinity"]["nodeAffinity"], {
            "preferredDuringSchedulingIgnoredDuringExecution": [{
                "weight": 1, "preference": {"matchExpressions": [{
                    "key": "eks.amazonaws.com/compute-type", "operator": "NotIn",
                    "values": ["fargate", "auto", "hybrid"]}]}}]})

    def test_seoul_consumes_configuration_and_wrapper_forwards_it(self):
        caller = module(load(CLUSTER / "main.tf"), "eks_cluster")
        self.assertEqual(caller["ebs_csi_controller_configuration_values"],
                         '${file("${path.module}/addon-values/ebs-csi-controller.json")}')
        eks = module(load(MODULE / "main.tf"), "eks")
        self.assertEqual(eks["cluster_addons"]["aws-ebs-csi-driver"], {
            "configuration_values": "${var.ebs_csi_controller_configuration_values}"})

    def test_default_null_and_osaka_does_not_opt_in(self):
        setting = next(v["ebs_csi_controller_configuration_values"]
                       for v in load(MODULE / "variables.tf")["variable"]
                       if "ebs_csi_controller_configuration_values" in v)
        self.assertIsNone(setting["default"])
        self.assertEqual(setting["type"], "string")
        self.assertIn("jsondecode", setting["validation"][0]["condition"])
        self.assertIn('"controller"', setting["validation"][0]["condition"])
        # Osaka is currently a scaffold, so do not assume a module is present.
        osaka = load(ROOT / "aws/terraform/environments/osaka/02-cluster/main.tf")
        for block in osaka.get("module", []):
            for caller in block.values():
                self.assertNotIn("ebs_csi_controller_configuration_values", caller)


if __name__ == "__main__":
    unittest.main()
