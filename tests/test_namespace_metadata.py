"""Offline checks for namespace metadata preservation, not runtime evidence."""

from pathlib import Path
import unittest

import hcl2
from hcl2.utils import SerializationOptions


ROOT = Path(__file__).resolve().parents[1]
OPTIONS = SerializationOptions(strip_string_quotes=True, with_comments=False,
                               explicit_blocks=False)


class NamespaceMetadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "aws/terraform/environments/seoul/02-cluster/secrets.tf"
        with path.open() as stream:
            doc = hcl2.load(stream, serialization_options=OPTIONS)
        cls.namespaces = {name: value for block in doc["resource"]
                          for name, value in block.get("kubernetes_namespace", {}).items()}

    def test_lab_namespace_labels_are_preserved(self):
        metadata = self.namespaces["labbit"]["metadata"][0]
        self.assertEqual(metadata["name"], "labbit")
        self.assertEqual(metadata["labels"], {
            "name": "labbit", "istio-injection": "enabled",
        })

    def test_only_argocd_tracking_annotation_is_external(self):
        namespace = self.namespaces["labbit"]
        ignored = namespace["lifecycle"][0]["ignore_changes"]
        self.assertEqual(ignored, [
            '${metadata[0].annotations["argocd.argoproj.io/tracking-id"]}'
        ])
        self.assertNotIn("annotations", namespace["metadata"][0])

    def test_argocd_namespace_does_not_gain_app_injection_labels(self):
        namespace = self.namespaces["argocd"]
        self.assertEqual(namespace["metadata"][0], {"name": "argocd"})
        self.assertNotIn("lifecycle", namespace)


if __name__ == "__main__":
    unittest.main()
