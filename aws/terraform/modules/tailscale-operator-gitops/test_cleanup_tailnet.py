"""실제 API 호출 없이 AWS 삭제 대상의 경계와 조회 모드를 검증한다."""
import contextlib
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("cleanup", Path(__file__).with_name("cleanup-tailnet.py"))
cleanup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cleanup)
SUFFIX = "test-tailnet.ts.net"
AWS = {"id": "aws-id", "name": "grafana-aws." + SUFFIX, "tags": ["tag:labbit-aws-ops-ui"]}
LOCAL = {"id": "local-id", "name": "grafana-local." + SUFFIX, "tags": ["tag:labbit-local-ops-ui"]}


class CleanupBoundaryTests(unittest.TestCase):
    def test_local_and_personal_devices_are_excluded(self):
        personal = {"id": "personal", "name": "laptop." + SUFFIX}
        self.assertEqual(cleanup.selected_devices([AWS, LOCAL, personal], SUFFIX), ["aws-id"])

    def test_foreign_tailnet_and_mixed_local_tag_abort(self):
        for device in [dict(AWS, name="grafana-aws.other-tailnet.ts.net"), dict(AWS, tags=AWS["tags"] + LOCAL["tags"])]:
            with self.subTest(device=device), self.assertRaises(cleanup.CleanupError):
                cleanup.selected_devices([device], SUFFIX)

    def test_default_mode_never_deletes(self):
        with patch.object(cleanup.sys, "argv", ["cleanup-tailnet.py"]), patch.dict(cleanup.os.environ, {"TAILSCALE_CLEANUP_DNS_SUFFIX": SUFFIX}), patch.object(cleanup, "access_token", return_value="test-token"), patch.object(cleanup, "request_json", return_value={"devices": [AWS, LOCAL]}) as api, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cleanup.main(), 0)
            self.assertEqual(api.call_count, 1)
            self.assertNotIn("method", api.call_args.kwargs)

    def test_apply_deletes_only_owned_aws_device(self):
        with patch.object(cleanup.sys, "argv", ["cleanup-tailnet.py", "--apply"]), patch.dict(cleanup.os.environ, {"TAILSCALE_CLEANUP_DNS_SUFFIX": SUFFIX}), patch.object(cleanup, "access_token", return_value="test-token"), patch.object(cleanup, "request_json", side_effect=[{"devices": [AWS, LOCAL]}, {}, {"devices": [LOCAL]}]) as api, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cleanup.main(), 0)
            writes = [call for call in api.call_args_list if call.kwargs.get("method") == "DELETE"]
            self.assertEqual(len(writes), 1)
            self.assertTrue(writes[0].args[0].endswith("/device/aws-id"))

    def test_failure_stops_without_secret_output(self):
        output = io.StringIO()
        with patch.object(cleanup.sys, "argv", ["cleanup-tailnet.py", "--apply"]), patch.dict(cleanup.os.environ, {"TAILSCALE_CLEANUP_DNS_SUFFIX": SUFFIX}), patch.object(cleanup, "access_token", side_effect=cleanup.CleanupError("test-sensitive-value")), contextlib.redirect_stderr(output):
            self.assertEqual(cleanup.main(), 1)
            self.assertNotIn("test-sensitive-value", output.getvalue())


if __name__ == "__main__":
    unittest.main()
