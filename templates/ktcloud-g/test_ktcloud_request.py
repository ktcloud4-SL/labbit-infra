"""Local mocks only. No credentials and no real cloud resources."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from ktcloud_g import KTCloudError
from ktcloud_request import load_request, main, resource_ids, submit_request

HERE = Path(__file__).parent
NETWORK = {"zoneid": "z1", "account": "a1", "domainid": "d1", "ipcount": 32}
NIC = {"networkid": "n1", "virtualmachineid": "v1"}


class NetworkTemplateTests(unittest.TestCase):
    def validate(self, command, parameters, execute=False):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"command": command, "parameters": parameters}))
            return load_request(str(path), execute=execute)

    def port_params(self):
        return {"ipaddressid": "ip1", "virtualmachineid": "vm1", "publicport": 2222,
                "privateport": 22, "protocol": "tcp", "cidrlist": ["203.0.113.10/32"]}

    def test_examples_preview_without_credentials(self):
        for path in (HERE / "examples").glob("*.example.json"):
            with self.subTest(path=path.name), patch("sys.argv", ["tool", "--api-version", "v2", "--config", str(path)]), \
                 patch("ktcloud_request.KTCloudG.from_env") as client, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
                client.assert_not_called()

    def test_execute_rejects_placeholders(self):
        with self.assertRaises(ValueError):
            load_request(str(HERE / "examples/network.example.json"), execute=True)

    def test_valid_network(self):
        command, params = self.validate("createNetwork", NETWORK, True)
        self.assertEqual(command, "createNetwork")
        self.assertEqual(params["ipcount"], 32)

    def test_network_rejects_unsupported_cidr(self):
        with self.assertRaises(ValueError):
            self.validate("createNetwork", {**NETWORK, "cidr": "10.0.0.0/24"})

    def test_bad_network_size(self):
        with self.assertRaises(ValueError):
            self.validate("createNetwork", {**NETWORK, "ipcount": 256})

    def test_ssh_requires_explicit_cidr(self):
        params = self.port_params()
        del params["cidrlist"]
        with self.assertRaises(ValueError):
            self.validate("createPortForwardingRule", params)

    def test_all_internet_cidr_rejected(self):
        params = self.port_params()
        params["cidrlist"] = ["0.0.0.0/0"]
        with self.assertRaises(ValueError):
            self.validate("createPortForwardingRule", params)

    def test_documented_reserved_port_rejected(self):
        params = self.port_params()
        params["publicport"] = 12000
        with self.assertRaises(ValueError):
            self.validate("createPortForwardingRule", params)

    def test_valid_port_forward(self):
        self.validate("createPortForwardingRule", self.port_params(), True)

    def test_auth_field_rejected(self):
        with self.assertRaises(ValueError):
            self.validate("associateIpAddress", {"zoneid": "z1", "apikey": "not-a-real-key"})

    def test_delete_not_exposed(self):
        with self.assertRaises(ValueError):
            self.validate("deleteNetwork", {"id": "n1"})

    def test_resource_ids_exclude_password(self):
        self.assertEqual(resource_ids({"virtualmachine": {"id": "v1", "password": "hidden"}}),
                         {"virtualmachine.id": "v1"})

    def test_sync_network_receipt(self):
        client = MagicMock(endpoint="https://example.invalid")
        client.call.return_value = {"network": {"id": "n1", "password": "hidden"}}
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory) / "r.json"
            submit_request(client, "createNetwork", NETWORK, path)
            data = json.loads(path.read_text())
            self.assertEqual(data["status"], "SUCCEEDED")
            self.assertEqual(data["resource_ids"], {"network.id": "n1"})
            self.assertNotIn("hidden", path.read_text())
            client.wait_job.assert_not_called()

    def test_async_nic_receipt(self):
        client = MagicMock(endpoint="https://example.invalid")
        client.call.return_value = {"jobid": "j1"}
        client.wait_job.return_value = {"nic": {"id": "nic1"}}
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory) / "r.json"
            submit_request(client, "addNicToVirtualMachine", NIC, path)
            data = json.loads(path.read_text())
            self.assertEqual(data["job_id"], "j1")
            self.assertEqual(data["resource_ids"], {"nic.id": "nic1"})
            client.wait_job.assert_called_once_with("j1")

    def test_same_receipt_blocks_second_submission(self):
        client = MagicMock(endpoint="https://example.invalid")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "r.json"
            path.write_text("{}")
            with self.assertRaises(ValueError):
                submit_request(client, "createNetwork", NETWORK, path)
            client.call.assert_not_called()

    def test_ambiguous_result_is_unknown_without_retry(self):
        client = MagicMock(endpoint="https://example.invalid")
        client.call.side_effect = KTCloudError("timeout")
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            path = Path(directory) / "r.json"
            with self.assertRaises(KTCloudError):
                submit_request(client, "createNetwork", NETWORK, path)
            self.assertEqual(json.loads(path.read_text())["status"], "UNKNOWN")
            self.assertEqual(client.call.call_count, 1)

    def test_missing_async_job_is_unknown(self):
        client = MagicMock(endpoint="https://example.invalid")
        client.call.return_value = {"id": "ip1"}
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            path = Path(directory) / "r.json"
            with self.assertRaises(KTCloudError):
                submit_request(client, "associateIpAddress", {"zoneid": "z1"}, path)
            self.assertEqual(json.loads(path.read_text())["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
