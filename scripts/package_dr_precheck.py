#!/usr/bin/env python3
"""Build an importable Lambda ZIP locally. Does not upload/deploy/create resources."""
import argparse
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ("__init__.py", "contract.py", "storage.py", "workflow.py", "handlers.py", "target_identity.py")


def build(destination):
    destination = Path(destination).resolve()
    if not destination.is_relative_to((ROOT / ".local").resolve()):
        raise ValueError("Output must remain under ignored .local")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            info = zipfile.ZipInfo("dr_precheck/" + name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (ROOT / "aws/lambda/dr_precheck" / name).read_bytes())
    return {"archive": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/dr-precheck-lambda.zip")
    args = parser.parse_args()
    print(json.dumps(build(args.output)))
