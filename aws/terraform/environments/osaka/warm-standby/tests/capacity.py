"""Inspect actual upstream node-group resources from Mock plans, never real AWS plans."""
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
result = subprocess.run(["terraform", f"-chdir={root}", "test", "-json", "-verbose"], capture_output=True, text=True, encoding="utf-8", check=True)
events = [json.loads(line) for line in result.stdout.splitlines()]
summary = next(e["test_summary"] for e in events if e["type"] == "test_summary")
assert summary["failed"] == 0 and summary["passed"] == 16, summary
plan = next(e["test_plan"] for e in events if e["type"] == "test_plan" and e["@testrun"] == "full_module_composition")
groups = {}
for change in plan["resource_changes"]:
    if change["type"] == "aws_eks_node_group":
        after = change["change"]["after"]
        groups[after["labels"]["labbit.io/node-role"]] = after
assert set(groups) == {"platform", "service", "observability", "gitops"}, groups.keys()
assert groups["service"]["instance_types"] == ["t3.medium"]
assert groups["service"]["capacity_type"] == "SPOT"
assert groups["platform"]["instance_types"] == ["t3.medium"]
assert groups["platform"]["capacity_type"] == "ON_DEMAND"
for role, count in {"platform": 1, "service": 1, "observability": 0, "gitops": 1}.items():
    assert groups[role]["scaling_config"][0]["desired_size"] == count, role
config = json.loads((root / "../preflight/deployment.example.json").read_text())
for role, after in groups.items():
    assert after["scaling_config"][0]["desired_size"] == config["foundation"]["node_group_configs"][role]["desired_size"], role
print("PASS actual Mock plan: platform/gitops each 1 x t3.medium ON_DEMAND; service 1 x t3.medium SPOT; observability desired=0; config matches")
