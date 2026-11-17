#!/usr/bin/env python3
"""Local FileStore Slack mock consumer. Never connects to AWS or Slack."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aws/lambda"))
from dr_precheck.notifications import dispatch
from dr_precheck.storage import FileStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--notice-key", required=True)
    parser.add_argument("--config", type=Path, default=Path(__file__).resolve().parents[1] / "runbooks/inputs/dr-notifications.example.json")
    parser.add_argument("--mock-response", choices=("ok", "rate-limit", "reject", "timeout"), required=True)
    args = parser.parse_args()
    settings = json.loads(args.config.read_bytes())
    settings["transport"] = "MOCK_ONLY"  # Explicit --mock-response, no network adapter.

    def transport(message, **kwargs):
        if args.mock_response == "timeout":
            raise TimeoutError("MOCK")
        return {"status_code": {"ok": 200, "rate-limit": 429, "reject": 403}[args.mock_response],
                "body": "ok", "retry_after_seconds": 30}

    print(json.dumps(dispatch(FileStore(args.store), args.notice_key, settings, transport=transport), sort_keys=True))


if __name__ == "__main__":
    main()
