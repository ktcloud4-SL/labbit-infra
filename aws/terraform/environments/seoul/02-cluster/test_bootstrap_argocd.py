"""Check the Terraform-to-Argo CD handoff without a live EKS cluster."""

import importlib.util
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("bootstrap", Path(__file__).with_name("bootstrap-argocd.py"))
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)

VALUES = {
    "cluster_name": "labbit-seoul-cluster",
    "cluster_endpoint": "https://example.eks.amazonaws.com",
    "cluster_oidc_issuer_url": "https://oidc.eks.ap-northeast-2.amazonaws.com/id/EXAMPLE",
    "tailscale_operator_client_id": "k123",
    "tailscale_operator_audience": "example-audience",
}


class BootstrapTests(unittest.TestCase):
    def test_terraform_outputs_are_required(self):
        incomplete = {key: {"value": value} for key, value in VALUES.items() if key != "tailscale_operator_audience"}
        with patch.object(bootstrap, "command", return_value=json.dumps(incomplete)):
            with self.assertRaisesRegex(RuntimeError, "tailscale_operator_audience"):
                bootstrap.terraform_values()

    def test_wrong_kubectl_cluster_blocks_apply(self):
        with patch.object(bootstrap, "command", return_value=json.dumps({"clusters": [{"cluster": {"server": "https://other"}}]})) as run:
            with self.assertRaisesRegex(RuntimeError, "endpoint"):
                bootstrap.check_cluster(VALUES, False)
            self.assertEqual(run.call_count, 1)

    def test_operator_receives_current_identity_and_ui_is_opt_in(self):
        operator = bootstrap.applications(VALUES, False)
        self.assertEqual(len(operator), 1)
        helm = operator[0]["spec"]["sources"][0]["helm"]
        self.assertEqual(
            [(p["name"], p["value"]) for p in helm["parameters"]],
            [("oauth.clientId", "k123"), ("oauth.audience", "example-audience")],
        )
        self.assertEqual(len(bootstrap.applications(VALUES, True)), 2)

    def test_preview_does_not_write_but_apply_does(self):
        with patch.object(bootstrap, "terraform_values", return_value=VALUES), patch.object(bootstrap, "check_cluster"), patch.object(bootstrap, "command") as run, contextlib.redirect_stdout(io.StringIO()):
            with patch.object(bootstrap.sys, "argv", ["bootstrap-argocd.py"]):
                self.assertEqual(bootstrap.main(), 0)
            run.assert_not_called()
            with patch.object(bootstrap.sys, "argv", ["bootstrap-argocd.py", "--apply"]):
                self.assertEqual(bootstrap.main(), 0)
            self.assertEqual(run.call_args.args, ("kubectl", "apply", "-f", "-"))
            self.assertIn("example-audience", run.call_args.kwargs["input_text"])

            with patch.object(bootstrap.sys, "argv", ["bootstrap-argocd.py", "--with-ops-ui", "--apply"]):
                self.assertEqual(bootstrap.main(), 0)
            self.assertIn("\n---\n", run.call_args.kwargs["input_text"])


if __name__ == "__main__":
    unittest.main()
