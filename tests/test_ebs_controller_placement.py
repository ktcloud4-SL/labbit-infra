"""Offline contracts only: no Kubernetes/AWS calls or Terraform state access."""

import copy
import json
import os
from pathlib import Path
import subprocess
import unittest

import hcl2
from hcl2.utils import SerializationOptions
import yaml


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

    def test_two_platform_controllers(self):
        self.assertEqual(self.controller["replicaCount"], 2)
        self.assertEqual(self.controller["nodeSelector"], {"labbit.io/node-role": "platform"})

    def test_managed_linux_selector_is_not_duplicated(self):
        # EKS appends its own OS selector. Repeating this key passes the loose
        # JSON schema but can fail during the managed add-on rendering stage.
        self.assertNotIn("kubernetes.io/os", self.controller["nodeSelector"])

    @unittest.skipUnless(os.environ.get("LABBIT_EBS_CHART_DIR"), "opt-in pinned EBS chart render")
    def test_pinned_render_rejects_old_duplicate_and_preserves_node_daemonsets(self):
        chart = Path(os.environ["LABBIT_EBS_CHART_DIR"])
        self.assertEqual(str(yaml.safe_load((chart / "Chart.yaml").read_text())["version"]), "2.67.2")

        class UniqueKeys(yaml.SafeLoader):
            pass

        def mapping(loader, node, deep=False):
            result = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node, deep=deep)
                if key in result:
                    raise yaml.constructor.ConstructorError("mapping", node.start_mark,
                                                            "duplicate key", key_node.start_mark)
                result[key] = loader.construct_object(value_node, deep=deep)
            return result

        UniqueKeys.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)

        def render(config):
            return subprocess.check_output([
                "helm", "template", "aws-ebs-csi-driver", str(chart), "--namespace", "kube-system",
                "--kube-version", "1.36.0", "-f", "-"], input=json.dumps(config), text=True, timeout=30)

        broken = copy.deepcopy(self.config)
        broken["controller"]["nodeSelector"]["kubernetes.io/os"] = "linux"
        with self.assertRaises(yaml.constructor.ConstructorError):
            list(yaml.load_all(render(broken), Loader=UniqueKeys))
        docs = [d for d in yaml.load_all(render(self.config), Loader=UniqueKeys) if d]
        baseline = [d for d in yaml.load_all(render({}), Loader=UniqueKeys) if d]
        controller = next(d for d in docs if d["kind"] == "Deployment")
        self.assertEqual(controller["spec"]["template"]["spec"]["nodeSelector"], {
            "kubernetes.io/os": "linux", "labbit.io/node-role": "platform"})
        self.assertEqual([d for d in docs if d["kind"] == "DaemonSet"],
                         [d for d in baseline if d["kind"] == "DaemonSet"])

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
                         '${trimspace(file("${path.module}/addon-values/ebs-csi-controller.json"))}')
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
