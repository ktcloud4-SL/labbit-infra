"""Backend ownership regressions; actual Helm rendering is a separate check."""
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "osaka_render", ROOT / "aws/terraform/environments/osaka/bootstrap/tests/render.py")
render = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render)


def obj(kind, name, namespace="labbit"):
    return {"kind": kind, "metadata": {"name": name, "namespace": namespace}}


class BackendContractTests(unittest.TestCase):
    def setUp(self):
        self.namespace = obj("Namespace", "labbit")
        self.namespace["metadata"]["labels"] = {"name": "labbit"}
        self.spc = obj("SecretProviderClass", "labbit-db-secret-provider")
        self.spc["spec"] = {"parameters": {"objects": "- objectAlias: db-dsn\n"}}
        self.values = {
            "replicaCount": 0, "serviceAccount": {"create": True, "name": "backend"},
            "env": [{"name": "LABBIT_DATABASE_DSN_FILE", "value": "/var/secrets/labbit/db-dsn"}],
            "secretFileMounts": [{"mountPath": "/var/secrets/labbit", "readOnly": True,
                "csi": {"driver": "secrets-store.csi.k8s.io", "readOnly": True,
                        "volumeAttributes": {"secretProviderClass": "labbit-db-secret-provider"}}}],
        }
        self.consumer = [obj("ServiceAccount", "backend"), obj("Deployment", "backend")]
        self.consumer[1]["spec"] = {"template": {"spec": {"serviceAccountName": "backend"}}}
        self.app = {"apiVersion": "argoproj.io/v1alpha1", "kind": "Application", "spec": {
            "source": {"repoURL": "git@github.com:ktcloud4-SL/labbit-gitops.git",
                "targetRevision": "main", "path": "charts/common-app", "helm": {
                    "releaseName": "backend", "valueFiles": ["../../environments/aws-osaka/apps/backend-values.yaml"]}},
            "destination": {"namespace": "labbit"}}}

    def validate_values(self, values):
        render.validate_delivery_candidate(self.namespace, self.namespace, "backend", self.spc, values)

    def test_infra_keeps_spc_without_backend_sa(self):
        self.assertIs(render.validate_backend_contract(
            [self.spc], "labbit", "backend"), self.spc)

    def test_infra_backend_sa_rejected(self):
        for namespace in ("labbit", "kube-system"):
            with self.subTest(namespace=namespace), self.assertRaisesRegex(AssertionError, "must not create"):
                render.validate_backend_contract([self.spc, obj("ServiceAccount", "backend", namespace)], "labbit", "backend")

    def test_backend_chart_cannot_hide_sa_by_omitting_namespace(self):
        account = obj("ServiceAccount", "backend")
        del account["metadata"]["namespace"]
        with self.assertRaisesRegex(AssertionError, "must not create"):
            render.validate_backend_contract([self.spc, account], "labbit", "backend")

    def test_missing_duplicate_or_wrong_namespace_spc_rejected(self):
        omitted = copy.deepcopy(self.spc)
        del omitted["metadata"]["namespace"]
        foreign = obj("SecretProviderClass", "labbit-db-secret-provider", "foreign")
        self.assertIs(render.validate_backend_contract([omitted], "labbit", "backend"), omitted)
        for documents in ([], [self.spc, self.spc], [foreign], [self.spc, omitted], [self.spc, foreign]):
            with self.subTest(documents=documents), self.assertRaises(AssertionError):
                render.validate_backend_contract(documents, "labbit", "backend")

    def test_current_values_and_rendered_consumer_accepted(self):
        self.validate_values(self.values)
        render.validate_backend_consumer(self.consumer, "labbit", "backend")
        for document in self.consumer:
            del document["metadata"]["namespace"]
        render.validate_backend_consumer(self.consumer, "labbit", "backend")

    def test_create_false_or_different_name_rejected(self):
        for patch in ({"create": False}, {"name": "osaka-backend"}):
            bad = copy.deepcopy(self.values)
            bad["serviceAccount"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(AssertionError):
                self.validate_values(bad)

    def test_file_mount_guards_and_inactive_candidate_preserved(self):
        for case in ("replicas", "file", "writable", "outer_writable", "spc"):
            bad = copy.deepcopy(self.values)
            if case == "replicas": bad["replicaCount"] = 1
            elif case == "file": bad["env"][0]["value"] = "/wrong/db-dsn"
            elif case == "writable": bad["secretFileMounts"][0]["csi"]["readOnly"] = False
            elif case == "outer_writable": bad["secretFileMounts"][0]["readOnly"] = False
            else: bad["secretFileMounts"][0]["csi"]["volumeAttributes"]["secretProviderClass"] = "foreign"
            with self.subTest(case=case), self.assertRaises(AssertionError):
                self.validate_values(bad)

    def test_consumer_missing_duplicate_sa_and_wrong_pod_sa_rejected(self):
        bad_pod = copy.deepcopy(self.consumer)
        bad_pod[1]["spec"]["template"]["spec"]["serviceAccountName"] = "default"
        for docs in (self.consumer[1:], self.consumer + [self.consumer[0]], bad_pod):
            with self.subTest(documents=docs), self.assertRaises(AssertionError):
                render.validate_backend_consumer(docs, "labbit", "backend")

    def test_wrong_namespace_or_sa_name_rejected(self):
        for index, field, value in ((0, "name", "foreign"), (0, "namespace", "foreign"), (1, "namespace", "foreign")):
            docs = copy.deepcopy(self.consumer)
            docs[index]["metadata"][field] = value
            with self.subTest(index=index, field=field), self.assertRaises(AssertionError):
                render.validate_backend_consumer(docs, "labbit", "backend")

    def test_gitops_namespace_or_spc_ownership_rejected(self):
        for extra in (obj("Namespace", "labbit"), self.spc):
            with self.subTest(extra=extra), self.assertRaises(AssertionError):
                render.validate_backend_consumer(self.consumer + [extra], "labbit", "backend")

    def test_application_overrides_paths_and_namespace_ownership_rejected(self):
        render.validate_application(self.app, "labbit")
        for case in ("parameters", "valueFiles", "path", "namespace", "sources", "managedNamespaceMetadata", "CreateNamespace"):
            app = copy.deepcopy(self.app)
            spec = app["spec"]
            if case == "parameters": spec["source"]["helm"]["parameters"] = [{"name": "serviceAccount.create", "value": "false"}]
            elif case == "valueFiles": spec["source"]["helm"]["valueFiles"].append("other.yaml")
            elif case == "path": spec["source"]["path"] = "other-chart"
            elif case == "namespace": spec["destination"]["namespace"] = "foreign"
            elif case == "sources": spec["sources"] = []
            elif case == "managedNamespaceMetadata": spec["syncPolicy"] = {case: {"labels": {}}}
            else: spec["syncPolicy"] = {"syncOptions": ["CreateNamespace=true"]}
            with self.subTest(case=case), self.assertRaises(AssertionError):
                render.validate_application(app, "labbit")

    def test_official_and_legacy_inputs_keep_current_ownership_requirement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "No supported"):
                render.load_delivery_candidate(root)
            proposal = root / "environments/aws-osaka/proposals/LBT-59-osaka-delivery"
            for path, value in ((proposal / "networking/namespace-osaka-proposal.yaml", self.namespace),
                                (proposal / "handoff-candidates/backend-handoff-values.yaml", self.values)):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(yaml.safe_dump(value), encoding="utf-8")
            layout, _, candidate, _, _ = render.load_delivery_candidate(root)
            self.assertEqual(layout, "proposal")
            candidate["serviceAccount"]["create"] = False
            with self.assertRaisesRegex(AssertionError, "GitOps must create"):
                self.validate_values(candidate)
            official = root / "environments/aws-osaka/apps/backend-values.yaml"
            official.parent.mkdir(parents=True)
            official.write_text(yaml.safe_dump(self.values), encoding="utf-8")
            app_path = root / "apps/aws-osaka/backend.yaml"
            app_path.parent.mkdir(parents=True)
            app_path.write_text(yaml.safe_dump(self.app), encoding="utf-8")
            layout, ns, candidate, _, app = render.load_delivery_candidate(root)
            self.assertEqual(layout, "official")
            self.assertIsNone(ns)
            self.validate_values(candidate)
            render.validate_application(app, "labbit")


if __name__ == "__main__":
    unittest.main()
