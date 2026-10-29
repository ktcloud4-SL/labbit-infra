import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("osaka_cost", Path(__file__).resolve().parents[1] / "osaka_cost.py")
cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cost)


class CostTests(unittest.TestCase):
    def test_price_az_must_match_actual_compute_placement(self):
        source = Path(cost.__file__).resolve().parents[1] / "aws/terraform/environments/osaka/preflight/deployment.example.json"
        with tempfile.TemporaryDirectory() as directory:
            config = json.loads(source.read_text())
            config["capacity_decision"]["compute_az"] = "ap-northeast-3c"
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(config))
            with patch.object(cost, "prices") as read, patch("sys.argv", ["cost", "--profile", "fixture", "--config", str(path), "--output", str(Path(directory) / "cost.json")]):
                with self.assertRaisesRegex(ValueError, "Compute AZ"):
                    cost.main()
                read.assert_not_called()
    def test_changed_nat_or_db_model_is_rejected_before_price_reads(self):
        source = Path(cost.__file__).resolve().parents[1] / "aws/terraform/environments/osaka/preflight/deployment.example.json"
        for field, value in (("single_nat_gateway", False), ("replica_instance_class", "db.t3.small"), ("replica_multi_az", True)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                config = json.loads(source.read_text())
                config["foundation"][field] = value
                path = Path(directory) / "config.json"
                path.write_text(json.dumps(config))
                with patch.object(cost, "prices") as read, patch("sys.argv", ["cost", "--profile", "fixture", "--config", str(path), "--output", str(Path(directory) / "cost.json")]):
                    with self.assertRaisesRegex(ValueError, "single NAT"):
                        cost.main()
                    read.assert_not_called()

    def run_report(self, directory, history, catalog=None):
        output = Path(directory) / "cost.json"
        response = SimpleNamespace(returncode=0, stdout=json.dumps({"SpotPriceHistory": history}))
        catalog = [{"unit": "Hrs", "usd": 0.1}] if catalog is None else catalog
        with patch.object(cost, "prices", return_value=catalog), patch.object(cost.subprocess, "run", return_value=response), patch("sys.argv", ["cost", "--profile", "fixture", "--output", str(output)]):
            cost.main()
        return json.loads(output.read_text())

    def test_only_selected_azs_and_latest_prices_are_extrapolated(self):
        history = [{"AvailabilityZone": az, "SpotPrice": rate, "Timestamp": timestamp} for az, rate, timestamp in [
            ("ap-northeast-3a", "0.02", "2026-10-29T01:00:00Z"),
            ("ap-northeast-3a", "0.09", "2026-10-28T01:00:00Z"),
            ("ap-northeast-3c", "0.03", "2026-10-29T01:00:00Z"),
            ("ap-northeast-3b", "0.001", "2026-10-29T01:00:00Z")]]
        with tempfile.TemporaryDirectory() as directory:
            report = self.run_report(directory, history)
        self.assertEqual(report["selected_hourly_subtotal_usd_range"], [0.62, 0.62])
        self.assertEqual(report["730h_usd_range_at_observed_rates"], [452.6, 452.6])

    def test_missing_selected_az_is_not_a_cheap_estimate(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "Missing selected-AZ"):
                self.run_report(directory, [])
            self.assertFalse((Path(directory) / "cost.json").exists())

    def test_missing_catalog_rate_is_not_silently_zero(self):
        history = [{"AvailabilityZone": az, "SpotPrice": "0.02", "Timestamp": "2026-10-29T01:00:00Z"} for az in ("ap-northeast-3a", "ap-northeast-3c")]
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "Missing/ambiguous"):
                self.run_report(directory, history, [])
            self.assertFalse((Path(directory) / "cost.json").exists())
