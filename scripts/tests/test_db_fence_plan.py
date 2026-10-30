import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_db_fence_plan import inspect


class FencePlanTests(unittest.TestCase):
    def fixture(self):
        result = [{"type": "test_summary", "test_summary": {"passed": 2, "failed": 0, "errored": 0, "skipped": 0}}]
        for run, sg in (("normal_root_attachment", "sg-11111111"), ("quarantine_root_attachment", "sg-33333333")):
            result.append({"type": "test_plan", "@testrun": run, "test_plan": {"resource_changes": [{"type": "aws_db_instance", "mode": "managed", "change": {"after": {"vpc_security_group_ids": [sg]}}}]}})
        return result

    def test_valid_consumers(self):
        self.assertEqual(len(inspect(self.fixture())["rds_security_group_ids"]), 2)

    def test_normal_sg_appended_to_quarantine_rejected(self):
        events = self.fixture()
        events[2]["test_plan"]["resource_changes"][0]["change"]["after"]["vpc_security_group_ids"].append("sg-11111111")
        with self.assertRaises(ValueError):
            inspect(events)

    def test_wrong_consumer_rejected(self):
        events = self.fixture()
        events[2]["test_plan"]["resource_changes"][0]["change"]["after"]["vpc_security_group_ids"] = ["sg-11111111"]
        with self.assertRaises(ValueError):
            inspect(events)

    def test_incomplete_and_duplicate_rejected(self):
        events = self.fixture()
        for invalid in (events[:-1], events + [copy.deepcopy(events[2])]):
            with self.subTest():
                with self.assertRaises(ValueError):
                    inspect(invalid)

    def test_skipped_or_missing_consumer_rejected(self):
        events = self.fixture()
        skipped = copy.deepcopy(events)
        skipped[0]["test_summary"]["skipped"] = 1
        missing = copy.deepcopy(events)
        missing[2]["test_plan"]["resource_changes"] = []
        for invalid in (skipped, missing):
            with self.subTest():
                with self.assertRaises(ValueError):
                    inspect(invalid)


if __name__ == "__main__":
    unittest.main()
