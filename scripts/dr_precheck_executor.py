#!/usr/bin/env python3
"""Local driver for the SAME task code used by Lambda. No AWS calls or recovery."""
import argparse
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aws/lambda"))
from dr_precheck.contract import CHECKS, utcnow
from dr_precheck.storage import FileStore
from dr_precheck import workflow

LOCAL = ROOT / ".local/dr-executor"
SCENARIOS = workflow.SCENARIOS


def synthetic_request(run_id, scenario="not-verified"):
    return {"run_id": run_id, "plan_ref": "synthetic-plan-r1", "max_age_seconds": 300,
            "scenario": scenario,
            "target": {"account_id": "000000000000", "region": "ap-northeast-3",
                       "db_instance_id": "synthetic-osaka-replica", "eks_cluster_name": "synthetic-osaka-eks",
                       "source_db_arn": "arn:aws:rds:ap-northeast-2:000000000000:db:synthetic-seoul-source",
                       "gitops_revision": "a" * 40, "stage": "prepared"}}


def run(run_id, scenario="not-verified", *, output_root=LOCAL, clock=utcnow):
    store = FileStore(output_root)
    # Every CLI invocation is a new execution; fixed RUN_ID reuse is rejected.
    handle = workflow.begin(synthetic_request(run_id, scenario), "local-" + uuid.uuid4().hex,
                            store, now=clock())["run"]
    for check_id in CHECKS:
        workflow.check_and_record(handle, check_id, store, now=clock())
    return workflow.finalize(handle, store, now=clock())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--scenario", choices=SCENARIOS, default="not-verified")
    args = parser.parse_args(argv)
    try:
        summary = run(args.run_id or "mock-" + uuid.uuid4().hex, args.scenario)
    except Exception:
        print(json.dumps({"execution_gate": "HOLD", "reason_code": "INPUT_OR_STORAGE_ERROR",
                          "recovery_authorized": False, "cloud_verified": False}))
        return 2
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["report"]["precheck_status"] == "READY_FOR_HUMAN_REVIEW" else 1


if __name__ == "__main__":
    sys.exit(main())
