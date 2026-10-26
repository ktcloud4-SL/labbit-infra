"""Offline source/render checks; never runs Terraform init/plan/apply or kubectl.

LABBIT_ISTIO_CHART_DIR must contain official istiod/gateway charts 1.30.6.
"""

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
VALUES = CLUSTER / "helm-values/platform-placement.yaml"
ROLE = "labbit.io/node-role"
HCL_OPTIONS = SerializationOptions(strip_string_quotes=True, with_comments=False)


class Placement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = os.environ.get("LABBIT_ISTIO_CHART_DIR")
        if not directory:
            raise RuntimeError("Set LABBIT_ISTIO_CHART_DIR to pinned istiod/gateway charts")
        cls.charts = Path(directory)
        with (CLUSTER / "helm.tf").open() as stream:
            cls.hcl = hcl2.load(stream, serialization_options=HCL_OPTIONS)
        cls.releases = {name: body for resource in cls.hcl["resource"]
                        for name, body in resource.get("helm_release", {}).items()}

    def test_only_istiod_and_gateway_consume_placement_file(self):
        expected = '${file("${path.module}/helm-values/platform-placement.yaml")}'
        consumers = set()
        for name, release in self.releases.items():
            if expected in release.get("values", []):
                consumers.add(name)
                self.assertEqual(release["version"], "1.30.6")
        self.assertEqual(consumers, {"istiod", "istio_ingressgateway"})

    def test_platform_role_exists(self):
        with (ROOT / "aws/terraform/modules/eks/main.tf").open() as stream:
            eks = hcl2.load(stream, serialization_options=HCL_OPTIONS)["module"][0]["eks"]
        self.assertEqual(eks["eks_managed_node_groups"]["platform"]["labels"][ROLE],
                         "platform")
        self.assertEqual(yaml.safe_load(VALUES.read_text()),
                         {"nodeSelector": {ROLE: "platform"}})

    def test_pinned_chart_render_and_only_selector_difference(self):
        for chart in ("istiod", "gateway"):
            with self.subTest(chart=chart):
                path = self.charts / chart
                self.assertEqual(str(yaml.safe_load(
                    (path / "Chart.yaml").read_text())["version"]), "1.30.6")
                command = ["helm", "template", chart, str(path),
                           "--namespace", "istio-system", "--kube-version", "1.36.0"]
                if chart == "istiod":
                    command.extend(["--set", "cni.enabled=true",
                                    "--set", "pilot.cni.enabled=true"])
                def render(extra):
                    output = subprocess.check_output(command + extra,
                                                     text=True, timeout=30)
                    return [doc for doc in yaml.safe_load_all(output) if doc]
                before = render([])
                after = render(["-f", str(VALUES)])
                deployments = [doc for doc in after if doc["kind"] == "Deployment"]
                self.assertEqual(len(deployments), 1)
                self.assertEqual(deployments[0]["spec"]["template"]["spec"]["nodeSelector"],
                                 {ROLE: "platform"})
                stripped = copy.deepcopy(after)
                for doc in stripped:
                    if doc["kind"] == "Deployment":
                        pod = doc["spec"]["template"]["spec"]
                        del pod["nodeSelector"]
                    # Istio also records chart inputs in a diagnostic ConfigMap.
                    # Allow only the exact selector value, not arbitrary config drift.
                    if doc["kind"] == "ConfigMap" and doc["metadata"]["name"] == "values":
                        for key in ("original-values", "merged-values"):
                            recorded = json.loads(doc["data"][key])
                            self.assertEqual(recorded.pop("nodeSelector"),
                                             {ROLE: "platform"})
                            doc["data"][key] = recorded
                # Charts may explicitly render an empty selector without overrides.
                for doc in before:
                    if doc["kind"] == "Deployment":
                        pod = doc["spec"]["template"]["spec"]
                        if not pod.get("nodeSelector"):
                            pod.pop("nodeSelector", None)
                    if doc["kind"] == "ConfigMap" and doc["metadata"]["name"] == "values":
                        for key in ("original-values", "merged-values"):
                            recorded = json.loads(doc["data"][key])
                            self.assertFalse(recorded.pop("nodeSelector", {}))
                            doc["data"][key] = recorded
                self.assertEqual(stripped, before)

    def test_pinned_charts_lint(self):
        for chart in ("istiod", "gateway"):
            with self.subTest(chart=chart):
                subprocess.run(["helm", "lint", str(self.charts / chart), "--strict",
                                "--kube-version", "1.36.0", "-f", str(VALUES)],
                               text=True, capture_output=True, check=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
