"""Inspect locally produced Terraform MOCK test JSONL; never calls AWS.

Do not publish the full JSONL: a Terraform plan can contain secrets even when
terminal output redacts them. Emit only fixture SG values and test status.
"""
import json
from pathlib import Path
import sys


def inspect(events):
    summaries = [e["test_summary"] for e in events if e.get("type") == "test_summary"]
    if len(summaries) != 1 or any(summaries[0].get(k, 0) for k in ("failed", "errored", "skipped")) or summaries[0].get("passed") != 2:
        raise ValueError("Both root MOCK tests must pass without skip/error")
    expected = {"normal_root_attachment": ["sg-11111111"], "quarantine_root_attachment": ["sg-33333333"]}
    found = {}
    for event in events:
        if event.get("type") != "test_plan":
            continue
        name = event.get("@testrun")
        if name not in expected or name in found:
            raise ValueError("Unexpected or duplicate MOCK plan")
        resources = [r for r in event["test_plan"]["resource_changes"] if r.get("type") == "aws_db_instance" and r.get("mode") == "managed"]
        if len(resources) != 1:
            raise ValueError("Expected exactly one real RDS consumer in root MOCK plan")
        groups = resources[0]["change"]["after"].get("vpc_security_group_ids")
        if groups != expected[name]:
            raise ValueError("RDS consumer attachment mismatch")
        found[name] = groups
    if set(found) != set(expected):
        raise ValueError("Missing root MOCK plan")
    return {"scope": "MOCK plan, no AWS", "rds_security_group_ids": found}


if __name__ == "__main__":
    try:
        result = inspect([json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines() if line.strip()])
    except (ValueError, KeyError, IndexError, OSError, TypeError):
        sys.exit("FAIL: invalid/incomplete root MOCK plan or RDS attachment mismatch")
    print(json.dumps(result, indent=2))
