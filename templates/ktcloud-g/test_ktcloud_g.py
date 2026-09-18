"""외부 API 호출 없이 서명·오류·비동기·중복 제출 방지 동작을 검사합니다."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs

import requests

from ktcloud_g import KTCloudError, KTCloudG, JobFailed, signed_query
from ktcloud_demo import load_vm_config, submit_vm


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.client = KTCloudG("unit-test-api-key", "unit-test-secret", "v1")
        self.client._session.close()
        self.client._session = MagicMock()

    def tearDown(self):
        self.client.close()

    def response(self, body, status=200):
        result = MagicMock()
        result.status_code = status
        result.json.return_value = body
        self.client._session.get.return_value = result
        return result

    def test_official_signature_vector(self):
        result = signed_query({
            "apiKey": "ktCloudApiKeyForTest", "command": "listAvailableProductTypes",
            "zoneid": "ABCDEF123456", "response": "json",
        }, "testSecretKey")
        self.assertEqual(parse_qs(result)["signature"], ["PUsx0feW1MOjhuPgcyTx6BNA7W0="])

    def test_case_spaces_and_reserved_characters(self):
        query = signed_query({"name": "Test A+B/C=한글"}, "test")
        self.assertIn("%20", query)
        self.assertEqual(parse_qs(query)["name"], ["Test A+B/C=한글"])

    def test_envelope_case_and_url(self):
        self.response({"listZonesResponse": {"zone": [{"id": "a"}]}})
        self.assertEqual(self.client.call("listZones")["zone"][0]["id"], "a")
        args, kwargs = self.client._session.get.call_args
        self.assertTrue(args[0].startswith(self.client.endpoint + "?"))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertIn("timeout", kwargs)

    def test_no_retry_or_signed_url_in_error(self):
        self.client._session.get.side_effect = requests.Timeout("secret signed URL")
        with self.assertRaises(KTCloudError) as caught:
            self.client.call("deployVirtualMachine")
        self.assertNotIn("secret signed URL", str(caught.exception))
        self.assertEqual(self.client._session.get.call_count, 1)

    def test_redirect_is_blocked(self):
        self.response({}, status=302)
        with self.assertRaises(KTCloudError):
            self.client.call("listZones")

    def test_http_error_does_not_echo_body(self):
        self.response({"errorresponse": {"errorcode": 431, "errortext": "hidden-key"}}, 431)
        with self.assertRaises(KTCloudError) as caught:
            self.client.call("listZones")
        self.assertNotIn("hidden-key", str(caught.exception))
        self.assertIn("431", str(caught.exception))

    def test_non_json_response(self):
        response = self.response({})
        response.json.side_effect = ValueError("invalid JSON")
        with self.assertRaises(KTCloudError):
            self.client.call("listZones")

    def test_reserved_parameters_rejected(self):
        with self.assertRaises(ValueError):
            self.client.call("listZones", apiKey="other")
        self.client._session.get.assert_not_called()

    def test_spacing(self):
        self.response({"listzonesresponse": {}})
        with patch("ktcloud_g.time.monotonic", side_effect=[100.0, 100.0, 100.05, 101.1]), \
             patch("ktcloud_g.time.sleep") as sleep:
            self.client.call("listZones")
            self.client.call("listZones")
        self.assertAlmostEqual(sleep.call_args.args[0], 1.05)

    def test_pending_then_success(self):
        self.client.call = MagicMock(side_effect=[
            {"jobstatus": 0}, {"jobstatus": 1, "jobresult": {"virtualmachine": {"id": "vm1"}}},
        ])
        with patch("ktcloud_g.time.sleep"):
            self.assertEqual(self.client.wait_job("j1")["virtualmachine"]["id"], "vm1")

    def test_job_failed(self):
        self.client.call = MagicMock(return_value={"jobstatus": 2})
        with self.assertRaises(JobFailed):
            self.client.wait_job("j1")

    def test_poll_timeout_is_not_cancellation(self):
        self.client.call = MagicMock()
        with patch("ktcloud_g.time.monotonic", side_effect=[0, 100]):
            with self.assertRaises(KTCloudError) as caught:
                self.client.wait_job("j1", timeout=10)
        self.assertIn("취소한 것은 아닙니다", str(caught.exception))
        self.client.call.assert_not_called()

    def test_receipt_prevents_same_file_resubmit(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "vm.json"
            receipt.write_text('{}')
            with self.assertRaises(ValueError):
                submit_vm(self.client, {"name": "test"}, receipt)
            self.client._session.get.assert_not_called()

    def test_unknown_submission_saved(self):
        self.client.call = MagicMock(side_effect=KTCloudError("timeout"))
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "vm.json"
            with self.assertRaises(KTCloudError):
                submit_vm(self.client, {"name": "test"}, receipt)
            record = json.loads(receipt.read_text())
            self.assertEqual(record["status"], "UNKNOWN")
            self.assertNotIn("unit-test-api-key", receipt.read_text())
            self.assertNotIn("unit-test-secret", receipt.read_text())

    def test_success_receipt(self):
        self.client.call = MagicMock(return_value={"id": "vm1", "jobid": "j1"})
        self.client.wait_job = MagicMock(return_value={"virtualmachine": {"id": "vm1", "password": "hidden"}})
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "vm.json"
            with patch("builtins.print") as output:
                submit_vm(self.client, {"name": "test"}, receipt)
            record = json.loads(receipt.read_text())
            self.assertEqual(record["status"], "SUCCEEDED")
            self.assertEqual(record["job_id"], "j1")
            self.assertNotIn("hidden", str(output.call_args_list))
            self.assertNotIn("hidden", receipt.read_text())

    def test_config_template_is_valid(self):
        config = load_vm_config(str(Path(__file__).parent / "vm.example.json"))
        self.assertEqual(config["name"], "labbit-test-worker-01")


if __name__ == "__main__":
    unittest.main()
