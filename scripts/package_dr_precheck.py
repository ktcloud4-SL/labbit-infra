#!/usr/bin/env python3
"""Build an importable Lambda ZIP locally. Does not upload/deploy/create resources."""
import argparse
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ("__init__.py", "contract.py", "storage.py", "workflow.py", "handlers.py", "target_identity.py", "identity_adapter.py")
PREDICATE_FILES = ("__init__.py", "read_only_verdict.py")


def build(destination):
    destination = Path(destination).resolve()
    if not destination.is_relative_to((ROOT / ".local").resolve()):
        raise ValueError("Output must remain under ignored .local")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        paths = [("dr_precheck/" + name, ROOT / "aws/lambda/dr_precheck" / name) for name in FILES]
        paths += [("dr_preflight_contract/" + name, ROOT / "scripts/dr_preflight_contract" / name) for name in PREDICATE_FILES]
        for destination_name, source in paths:
            info = zipfile.ZipInfo(destination_name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, source.read_bytes())
    return {"archive": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/dr-precheck-lambda.zip")
    args = parser.parse_args()
    print(json.dumps(build(args.output)))
