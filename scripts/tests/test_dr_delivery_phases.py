"""Real pinned Git fixture + Fake Kubernetes reads. No cloud calls/mutations."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import dr_delivery_phases as d
import test_dr_delivery_inputs as fixtures


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.DeliveryInputTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.request = copy.deepcopy(self.fixture.request)
        self.repo = self.fixture.repo

    def reader(self, resource, namespace, name):
        if resource == "api":
            return {"groupVersion": name, "resources": [{"name": "applications", "namespaced": True}]}
        if resource == "namespace":
            return {"metadata": {"name": name}, "status": {"phase": "Active"}}
        if resource == "pods": return {"metadata": {}, "items": []}
        return None

    def run_phase(self, reader=None, phase="pre-activation", **kwargs):
        return d.collect(self.repo, self.request, phase, reader=reader or self.reader, **kwargs)

    def check(self, report, name):
        return next(x for x in report["checks"] if x["check_id"] == name)

    def test_absent_apps_and_zero_pods_are_expected_but_never_whole_delivery_pass(self):
        report = self.run_phase()
        for role in d.ROLES:
            for suffix in ("APPLICATION", "DEPLOYMENT", "PODS"):
                self.assertEqual(self.check(report, role.upper() + "_" + suffix)["status"], "PASS")
        self.assertEqual(sum(x["query_state"] == "ABSENT" for x in report["queries"]), 4)
        self.assertEqual(report["execution_gate"], "HOLD")
        self.assertFalse(report["recovery_authorized"])
        self.assertFalse(report["cloud_verified"])
        self.assertFalse(report["legacy_adapter_compatible"])
        self.assertEqual(report["phase_status"], "NOT_VERIFIED")
        self.assertEqual(report["delivery_config_status"], "NOT_VERIFIED")
        self.assertEqual(report["post_activation_execution"], "DEFERRED_UNTIL_MANUAL_ACTIVATION")

    def test_no_live_reader_never_claims_absence(self):
        report = d.collect(self.repo, self.request, "pre-activation")
        self.assertTrue(all(x["query_state"] == "NOT_QUERIED" for x in report["queries"]))
        self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "NOT_VERIFIED")

    def test_auth_error_is_not_absence_and_raw_error_is_not_captured(self):
        def denied(*args): raise RuntimeError("SECRET_TOKEN_DO_NOT_CAPTURE")
        report = self.run_phase(denied)
        self.assertTrue(all(x["query_state"] == "QUERY_FAILED" for x in report["queries"]))
        self.assertNotIn("SECRET_TOKEN", json.dumps(report))
        self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "NOT_VERIFIED")

    def test_namespace_or_api_missing_does_not_prove_workload_absence(self):
        for missing in ("namespace", "api"):
            with self.subTest(missing=missing):
                def read(resource, *args): return None if resource == missing else self.reader(resource, *args)
                report = self.run_phase(read)
                self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "NOT_VERIFIED")

    def test_terminating_namespace_is_failure(self):
        def read(resource, namespace, name):
            obj = self.reader(resource, namespace, name)
            if resource == "namespace": obj["status"]["phase"] = "Terminating"
            return obj
        self.assertEqual(self.run_phase(read)["phase_status"], "FAIL")

    def test_incomplete_or_malformed_pod_lists_do_not_prove_zero(self):
        examples = ({"metadata": {"continue": "next"}, "items": []},
                    {"metadata": {}, "items": None}, {},
                    {"metadata": {}, "items": [{"metadata": {"namespace": "wrong"}}]})
        for obj in examples:
            with self.subTest(obj=obj):
                def read(resource, *args): return obj if resource == "pods" else self.reader(resource, *args)
                self.assertEqual(self.check(self.run_phase(read), "BACKEND_PODS")["status"], "NOT_VERIFIED")

    def test_unexpected_pod_is_failure_even_if_other_queries_fail(self):
        def read(resource, namespace, name):
            if resource == "pods":
                return {"metadata": {}, "items": [{"metadata": {"namespace": namespace,
                        "labels": {"app.kubernetes.io/instance": name.split("=")[1]}},
                        "status": {"phase": "Pending"}}]}
            raise RuntimeError()
        report = self.run_phase(read)
        self.assertEqual(self.check(report, "BACKEND_PODS")["status"], "FAIL")
        self.assertEqual(report["phase_status"], "FAIL")

    def deployment(self, role, replicas=0):
        return {"metadata": {"name": role, "namespace": "labbit", "generation": 2},
                "spec": {"replicas": replicas, "template": {"spec": {
                    "containers": [{"name": "common-app", "image": f"ghcr.io/ktcloud4-sl/{role}:sha-123abcd",
                                    "env": [{"value": "SECRET_DO_NOT_CAPTURE"}]}],
                    "imagePullSecrets": [{"name": "ghcr-secret"}],
                    "volumes": [{"csi": {"volumeAttributes": {"secretProviderClass": "db-provider"}}}]}}},
                "status": {"observedGeneration": 2, "readyReplicas": replicas, "availableReplicas": replicas}}

    def registered_reader(self, resource, namespace, name):
        if resource == "applications.argoproj.io":
            obj = copy.deepcopy(self.fixture.apps[name])
            obj["status"] = {"sync": {"status": "Synced", "revision": self.request["target"]["gitops_revision"]},
                             "health": {"status": "Healthy"}}
            return obj
        if resource == "deployment": return self.deployment(name)
        return self.reader(resource, namespace, name)

    def test_registered_zero_replica_profile_and_absent_profile_both_supported(self):
        report = self.run_phase(self.registered_reader)
        self.assertEqual(self.check(report, "BACKEND_DEPLOYMENT")["status"], "PASS")
        self.assertNotIn("SECRET_DO_NOT_CAPTURE", json.dumps(report))
        self.assertEqual(len(report["git_source_sha256"]), 4)

    def test_live_source_mismatch_is_fail_even_if_status_missing(self):
        def read(resource, namespace, name):
            obj = self.registered_reader(resource, namespace, name)
            if resource == "applications.argoproj.io":
                obj["spec"]["source"]["path"] = "wrong"
                obj.pop("status", None)
            return obj
        self.assertEqual(self.check(self.run_phase(read), "BACKEND_APPLICATION")["status"], "FAIL")

    def test_stale_generation_and_image_mismatch_preserve_known_fail(self):
        def read(resource, namespace, name):
            obj = self.registered_reader(resource, namespace, name)
            if resource == "deployment":
                obj["status"]["observedGeneration"] = 1
                obj["spec"]["template"]["spec"]["containers"][0]["image"] = "wrong:sha-123abcd"
            return obj
        self.assertEqual(self.check(self.run_phase(read), "BACKEND_DEPLOYMENT")["status"], "FAIL")

    def test_post_requires_stage_and_explicit_activation_plan_before_any_reads(self):
        read = unittest.mock.Mock()
        with self.assertRaises(ValueError): self.run_phase(read, "post-activation")
        self.request["target"]["stage"] = "active"
        for plan in (None, {}, {"backend": True, "web": 1}, {"backend": 0, "web": 1}):
            with self.assertRaises(ValueError): self.run_phase(read, "post-activation", activation_replicas=plan)
        read.assert_not_called()

    def test_post_missing_workload_fails_without_launching_it(self):
        self.request["target"]["stage"] = "active"
        report = self.run_phase(phase="post-activation", activation_replicas={"backend": 1, "web": 1})
        self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "FAIL")
        self.assertEqual(report["phase_status"], "FAIL")
        self.assertEqual(report["standby_workloads"]["backend"]["replicas"], 0)

    def test_post_ready_metadata_keeps_provenance_mount_and_functions_unverified(self):
        self.request["target"]["stage"] = "active"
        def read(resource, namespace, name):
            if resource == "deployment": return self.deployment(name, 1)
            if resource == "pods":
                return {"metadata": {}, "items": [{"metadata": {"namespace": namespace,
                        "labels": {"app.kubernetes.io/instance": name.split("=")[1]}},
                        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]}}]}
            return self.registered_reader(resource, namespace, name)
        report = self.run_phase(read, "post-activation", activation_replicas={"backend": 1, "web": 1})
        for name in ("BACKEND_APPLICATION", "BACKEND_DEPLOYMENT", "BACKEND_PODS"):
            self.assertEqual(self.check(report, name)["status"], "PASS")
        for name in ("RUNTIME_PROVENANCE", "REQUIRED_SETTINGS", "SERVICE_FUNCTIONS", "SINGLE_WRITER"):
            self.assertEqual(self.check(report, name)["status"], "NOT_VERIFIED")
        self.assertEqual(report["phase_status"], "NOT_VERIFIED")
        self.assertEqual(report["execution_gate"], "HOLD")

    def test_wrong_named_object_is_unverified_not_absent(self):
        def read(resource, namespace, name):
            if resource == "deployment": return self.deployment("wrong")
            return self.reader(resource, namespace, name)
        self.assertEqual(self.check(self.run_phase(read), "BACKEND_DEPLOYMENT")["status"], "NOT_VERIFIED")

    def active_override_reader(self, resource, namespace, name):
        obj = self.registered_reader(resource, namespace, name)
        if resource == "applications.argoproj.io":
            obj["spec"]["source"]["targetRevision"] = self.request["target"]["gitops_revision"]
            obj["spec"]["source"]["helm"]["parameters"] = [{"name": "replicaCount", "value": "1"}]
        elif resource == "deployment":
            obj = self.deployment(name, 1)
        elif resource == "pods":
            obj["items"] = [{"metadata": {"namespace": namespace,
                "labels": {"app.kubernetes.io/instance": name.split("=")[1]}},
                "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]}}]
        return obj

    def active_override_report(self, reader=None, **kwargs):
        self.request["target"]["stage"] = "active"
        return self.run_phase(reader or self.active_override_reader, "post-activation",
                              activation_replicas={"backend": 1, "web": 1}, **kwargs)

    def test_trial_override_requires_explicit_profile_and_keeps_all_safety_gaps(self):
        default = self.active_override_report()
        self.assertEqual(self.check(default, "BACKEND_APPLICATION")["status"], "FAIL")
        report = self.active_override_report(activation_profile="pinned-replica-override")
        for role in d.ROLES:
            for suffix in ("APPLICATION", "DEPLOYMENT", "PODS"):
                self.assertEqual(self.check(report, role.upper() + "_" + suffix)["status"], "PASS")
        self.assertEqual(report["activation_profile"], "pinned-replica-override")
        self.assertEqual(report["phase_status"], "NOT_VERIFIED")
        self.assertEqual(report["execution_gate"], "HOLD")
        self.assertFalse(report["recovery_authorized"])
        self.assertFalse(report["legacy_adapter_compatible"])
        self.assertFalse(report["cloud_verified"])
        self.assertNotIn("SECRET_DO_NOT_CAPTURE", json.dumps(report))

    def test_override_profile_rejects_other_revision_path_repo_values_and_parameters(self):
        variants = [
            ("targetRevision", "main"), ("targetRevision", "f" * 40),
            ("path", "charts/other"), ("repoURL", "git@example.invalid:other/repo.git"),
            ("helm", {"valueFiles": ["wrong.yaml"], "parameters": [{"name": "replicaCount", "value": "1"}]}),
        ]
        for key, value in variants:
            with self.subTest(key=key, value=value):
                def read(resource, namespace, name):
                    obj = self.active_override_reader(resource, namespace, name)
                    if resource == "applications.argoproj.io": obj["spec"]["source"][key] = value
                    return obj
                report = self.active_override_report(read, activation_profile="pinned-replica-override")
                self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "FAIL")
        for mutation in ("duplicate", "image", "value", "forceString", "valuesObject"):
            with self.subTest(mutation=mutation):
                def read(resource, namespace, name):
                    obj = self.active_override_reader(resource, namespace, name)
                    if resource == "applications.argoproj.io":
                        helm = obj["spec"]["source"]["helm"]
                        if mutation == "duplicate": helm["parameters"] *= 2
                        elif mutation == "image": helm["parameters"].append({"name": "image.tag", "value": "other"})
                        elif mutation == "value": helm["parameters"][0]["value"] = "2"
                        elif mutation == "forceString": helm["parameters"][0]["forceString"] = True
                        else: helm["valuesObject"] = {"replicaCount": 9}
                    return obj
                report = self.active_override_report(read, activation_profile="pinned-replica-override")
                self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "FAIL")

    def test_profile_does_not_hide_deployment_image_replica_or_sync_mismatch(self):
        for mutation in ("image", "replicas", "sync", "revision"):
            with self.subTest(mutation=mutation):
                def read(resource, namespace, name):
                    obj = self.active_override_reader(resource, namespace, name)
                    if resource == "deployment" and mutation == "image":
                        obj["spec"]["template"]["spec"]["containers"][0]["image"] = "other:tag"
                    if resource == "deployment" and mutation == "replicas": obj["spec"]["replicas"] = 2
                    if resource == "applications.argoproj.io" and mutation in ("sync", "revision"):
                        obj["status"]["sync"]["status" if mutation == "sync" else "revision"] = "wrong"
                    return obj
                report = self.active_override_report(read, activation_profile="pinned-replica-override")
                self.assertEqual(report["phase_status"], "FAIL")
                self.assertEqual(report["execution_gate"], "HOLD")

    def test_profile_rejected_before_queries_when_unknown_or_pre_activation(self):
        read = unittest.mock.Mock()
        for profile in ("unknown", "pinned-replica-override"):
            with self.assertRaises(ValueError): self.run_phase(read, activation_profile=profile)
        self.request["target"]["stage"] = "active"
        with self.assertRaises(ValueError):
            self.run_phase(read, "post-activation", activation_replicas={"backend": 1, "web": 1},
                           activation_profile="unknown")
        read.assert_not_called()

    def test_multi_source_coexistence_is_unsupported_in_all_profiles(self):
        for phase, profile in (("pre-activation", "git-source"), ("post-activation", "git-source"),
                               ("post-activation", "pinned-replica-override")):
            for sources in ([{"repoURL": "https://example.invalid/foreign.git", "path": "other",
                              "targetRevision": "main"}], [], None, "bad"):
                with self.subTest(phase=phase, profile=profile, sources=sources):
                    self.request["target"]["stage"] = d.PHASES[phase]
                    def read(resource, namespace, name):
                        obj = (self.active_override_reader if profile == "pinned-replica-override"
                               else self.registered_reader)(resource, namespace, name)
                        if resource == "applications.argoproj.io": obj["spec"]["sources"] = sources
                        return obj
                    report = self.run_phase(read, phase, activation_profile=profile,
                        activation_replicas={"backend": 1, "web": 1} if phase == "post-activation" else None)
                    self.assertEqual(self.check(report, "BACKEND_APPLICATION")["status"], "FAIL")
                    self.assertEqual(report["execution_gate"], "HOLD")

    def test_pinned_git_multi_source_is_rejected_before_queries(self):
        app = copy.deepcopy(self.fixture.apps["backend"])
        app["spec"]["sources"] = [{"repoURL": "https://example.invalid/foreign.git", "path": "other"}]
        self.fixture.write("apps/aws-osaka/backend.yaml", app); self.fixture.commit()
        self.request["target"]["gitops_revision"] = self.fixture.git("rev-parse", "HEAD").strip()
        read = unittest.mock.Mock()
        with self.assertRaisesRegex(ValueError, "MULTI_SOURCE_GIT_NOT_SUPPORTED"):
            self.run_phase(read)
        read.assert_not_called()

    def test_cli_passes_explicit_profile_and_refuses_existing_output(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".local") as folder:
            folder = Path(folder)
            request = folder / "request.json"; replicas = folder / "replicas.json"; output = folder / "out.json"
            self.request["target"]["stage"] = "active"
            request.write_text(json.dumps(self.request), encoding="utf-8")
            replicas.write_text('{"backend":1,"web":1}', encoding="utf-8")
            argv = ["dr_delivery_phases", "--repo", str(self.repo), "--request", str(request),
                    "--phase", "post-activation", "--activation-replicas", str(replicas),
                    "--activation-profile", "pinned-replica-override", "--output", str(output)]
            with patch.object(sys, "argv", argv), patch("builtins.print"):
                self.assertEqual(d.main(), 0)
                raw = output.read_bytes(); report = json.loads(raw)
                self.assertEqual(report["activation_profile"], "pinned-replica-override")
                self.assertTrue(all(q["query_state"] == "NOT_QUERIED" for q in report["queries"]))
                self.assertEqual(report["execution_gate"], "HOLD")
                self.assertEqual(d.main(), 2)
                self.assertEqual(output.read_bytes(), raw)

    def test_cli_reader_uses_context_get_only_and_distinguishes_empty_from_error(self):
        read = d.kubectl_reader("kubectl", self.request["target"])
        with patch.object(d, "bounded", return_value=b"") as command:
            self.assertIsNone(read("deployment", "labbit", "backend"))
            args = command.call_args.args[0]
            self.assertIn(d.context(self.request["target"]), args)
            self.assertEqual(args[-6:], ["get", "deployment", "backend", "--ignore-not-found", "-o", "json"])
        with patch.object(d, "bounded", side_effect=RuntimeError()):
            with self.assertRaises(RuntimeError): read("deployment", "labbit", "backend")
        with self.assertRaises(ValueError): read("secrets", "labbit", "db")

    def test_null_namespace_status_is_unknown_and_does_not_attest_absence(self):
        def read(resource, namespace, name):
            obj = self.reader(resource, namespace, name)
            if resource == "namespace": obj["status"] = None
            return obj
        report = self.run_phase(read)
        self.assertEqual(self.check(report, "NAMESPACE_LABBIT")["status"], "NOT_VERIFIED")
        self.assertEqual(self.check(report, "BACKEND_DEPLOYMENT")["status"], "NOT_VERIFIED")

    def test_known_replica_mismatch_survives_null_status(self):
        def read(resource, namespace, name):
            if resource == "deployment":
                obj = self.deployment(name, 7); obj["status"] = None; return obj
            return self.reader(resource, namespace, name)
        report = self.run_phase(read)
        self.assertEqual(self.check(report, "BACKEND_DEPLOYMENT")["status"], "FAIL")
        self.assertEqual(report["phase_status"], "FAIL")

    def test_malformed_nested_objects_keep_partial_report(self):
        for resource, field in (("applications.argoproj.io", "spec"), ("deployment", "spec"),
                                ("deployment", "status")):
            for value in (None, [], "bad"):
                with self.subTest(resource=resource, field=field, value=value):
                    def read(res, namespace, name):
                        obj = self.registered_reader(res, namespace, name)
                        if res == resource: obj[field] = value
                        return obj
                    report = self.run_phase(read)
                    label = "BACKEND_APPLICATION" if resource.startswith("applications") else "BACKEND_DEPLOYMENT"
                    self.assertEqual(self.check(report, label)["status"], "NOT_VERIFIED")

    def test_malformed_containers_volumes_and_pod_status_are_unverified(self):
        for field in ("containers", "volumes", "imagePullSecrets"):
            def read(resource, namespace, name):
                obj = self.registered_reader(resource, namespace, name)
                if resource == "deployment": obj["spec"]["template"]["spec"][field] = None
                return obj
            self.assertEqual(self.check(self.run_phase(read), "BACKEND_DEPLOYMENT")["status"], "NOT_VERIFIED")
        self.request["target"]["stage"] = "active"
        def read(resource, namespace, name):
            if resource == "pods":
                return {"metadata": {}, "items": [{"metadata": {"namespace": namespace,
                        "labels": {"app.kubernetes.io/instance": name.split("=")[1]}}, "status": None}]}
            return self.registered_reader(resource, namespace, name)
        report = self.run_phase(read, "post-activation", activation_replicas={"backend": 1, "web": 1})
        self.assertEqual(self.check(report, "BACKEND_PODS")["status"], "NOT_VERIFIED")

    def test_missing_duplicate_invalid_ready_are_unknown_but_explicit_not_ready_fails(self):
        self.request["target"]["stage"] = "active"
        examples = [([], "NOT_VERIFIED"),
                    ([{"type": "Ready", "status": "Unknown"}], "NOT_VERIFIED"),
                    ([{"type": "Ready", "status": "True"}] * 2, "NOT_VERIFIED"),
                    ([{"type": "Ready", "status": "False"}], "FAIL")]
        for conditions, expected in examples:
            def read(resource, namespace, name):
                if resource == "pods":
                    return {"metadata": {}, "items": [{"metadata": {"namespace": namespace,
                            "labels": {"app.kubernetes.io/instance": name.split("=")[1]}},
                            "status": {"phase": "Running", "conditions": conditions}}]}
                return self.registered_reader(resource, namespace, name)
            report = self.run_phase(read, "post-activation", activation_replicas={"backend": 1, "web": 1})
            self.assertEqual(self.check(report, "BACKEND_PODS")["status"], expected)

    def test_invalid_phase_values_and_known_pending_are_distinguished(self):
        self.assertIsNone(d.pod_readiness({"metadata": {}, "status": {"phase": "bad", "conditions": []}}))
        self.assertIs(d.pod_readiness({"metadata": {}, "status": {"phase": "Pending"}}), False)
        def read(resource, namespace, name):
            obj = self.reader(resource, namespace, name)
            if resource == "namespace": obj["status"]["phase"] = ""
            return obj
        self.assertEqual(self.check(self.run_phase(read), "NAMESPACE_LABBIT")["status"], "NOT_VERIFIED")


if __name__ == "__main__": unittest.main()
