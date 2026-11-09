import json
import unittest
from unittest.mock import patch

import bootstrap_grafana_secret as bootstrap


class Bootstrap(unittest.TestCase):
    def test_wrong_account_does_not_prompt_or_write(self):
        with patch.object(bootstrap, "aws_json", return_value={"Account": "wrong"}) as aws:
            with self.assertRaises(RuntimeError):
                bootstrap.initialize("fixture", lambda _: self.fail("must not prompt"))
            self.assertEqual(aws.call_count, 1)

    def test_existing_version_is_never_overwritten(self):
        with patch.object(bootstrap, "aws_json", side_effect=[
            {"Account": bootstrap.ACCOUNT},
            {"Name": bootstrap.SECRET, "VersionIdsToStages": {"fixture": ["AWSCURRENT"]}},
        ]) as aws:
            with self.assertRaises(RuntimeError):
                bootstrap.initialize("fixture", lambda _: self.fail("must not prompt"))
            self.assertEqual(aws.call_count, 2)

    def test_empty_secret_is_initialized_via_stdin_not_arguments(self):
        with patch.object(bootstrap.subprocess, "run") as run:
            run.side_effect = [
                type("Result", (), {"returncode": 0, "stdout": json.dumps(value)})()
                for value in [{"Account": bootstrap.ACCOUNT}, {"Name": bootstrap.SECRET}, {"VersionId": "fixture"}]
            ]
            result = bootstrap.initialize("fixture", lambda _: "fixture-value")
            command = run.call_args.args[0]
            self.assertNotIn("fixture-value", command)
            self.assertIn("file:///dev/stdin", command)
            self.assertEqual(json.loads(run.call_args.kwargs["input"]), {"admin-password": "fixture-value"})
            self.assertTrue(result["version_created"])

    def test_mismatch_does_not_write(self):
        with patch.object(bootstrap, "aws_json", side_effect=[{"Account": bootstrap.ACCOUNT}, {"Name": bootstrap.SECRET}]) as aws:
            values = iter(["fixture-a", "fixture-b"])
            with self.assertRaises(RuntimeError):
                bootstrap.initialize("fixture", lambda _: next(values))
            self.assertEqual(aws.call_count, 2)


if __name__ == "__main__":
    unittest.main()
