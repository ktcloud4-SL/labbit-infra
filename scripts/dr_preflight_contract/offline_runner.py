"""Command-line OFFLINE contract handoff runner (no AWS or mutation).

Never forwards raw source responses or credentials to stdout; the checker only
inspects unauthenticated claims. A successful process exit is NOT a DR GO.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from assemble_preflight import assemble_preflight
from preflight_contract import review

MAX_BYTES = 1024 * 1024
FIELDS = frozenset({
    "run_id", "identity_plan", "replica_plan", "delivery_plan",
    "observations", "observed_at_utc", "evidence",
})


def _unique_pairs(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("DUPLICATE_JSON_KEY")
        data[key] = value
    return data


def _reject_nonstandard_number(_):
    raise ValueError("NONSTANDARD_JSON_NUMBER")


def load_input(path: Path) -> dict:
    """Read only bounded JSON input; reject duplicate keys and NaN/Infinity."""
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("INPUT_SIZE_INVALID")
    data = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_pairs,
        parse_constant=_reject_nonstandard_number,
    )
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError("INPUT_KEYS_INVALID")
    return data


def evaluate(payload: dict, *, now_utc: str, max_age_seconds: int) -> dict:
    """Return safe contract summary only. This NEVER authorizes a DR operation."""
    combined = assemble_preflight(
        run_id=payload["run_id"],
        identity_plan=payload["identity_plan"],
        replica_plan=payload["replica_plan"],
        delivery_plan=payload["delivery_plan"],
        observations=payload["observations"],
        observed_at_utc=payload["observed_at_utc"],
        evidence=payload["evidence"],
        now_utc=now_utc,
    )
    return review(combined, now_utc=now_utc, max_age_seconds=max_age_seconds)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="OFFLINE DR claims checker; no DR GO")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--now-utc", required=True)
    parser.add_argument("--max-age-seconds", required=True, type=int)
    args = parser.parse_args(argv)

    try:
        payload = load_input(args.input)
        outcome = evaluate(
            payload, now_utc=args.now_utc,
            max_age_seconds=args.max_age_seconds,
        )
        # The review result intentionally contains no provider responses or
        # arbitrary input errors, original Evidence URIs, or credential values.
        print(json.dumps(outcome, sort_keys=True, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, OverflowError):
        # Do not echo the path, exception or raw bytes: they may contain secrets.
        print(json.dumps({
            "schema_version": "labbit.dr.preflight-contract.v0.1",
            "contract_review": "HOLD",
            "execution_gate": "HOLD",
            "dr_approved": False,
            "live_cloud_state_verified": False,
            "reason": "OFFLINE_INVALID_INPUT",
        }, sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
