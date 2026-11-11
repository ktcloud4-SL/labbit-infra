#!/usr/bin/env python3
"""Build an importable Lambda ZIP locally. Does not upload/deploy/create resources."""
import argparse
import hashlib
from importlib.metadata import distributions
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ("__init__.py", "contract.py", "storage.py", "workflow.py", "handlers.py", "target_identity.py", "identity_adapter.py", "replica_metadata.py", "delivery_adapter.py", "phase_delivery.py", "notifications.py", "slack_delivery.py")
PREDICATE_FILES = ("__init__.py", "read_only_verdict.py", "replica_verdict.py", "delivery_verdict.py")
SDK_PACKAGES = ("boto3", "botocore", "jmespath", "s3transfer", "dateutil", "urllib3", "six.py")
SDK_VERSIONS = {"boto3": "1.43.127", "botocore": "1.43.127", "jmespath": "1.1.0",
                "s3transfer": "0.19.3", "python-dateutil": "2.9.0.post0", "urllib3": "2.8.0", "six": "1.17.0"}


def sdk_files(directory):
    directory = Path(directory).resolve()
    installed = {item.metadata["Name"].lower().replace("_", "-"): item for item in distributions(path=[str(directory)])}
    if any(name not in installed or installed[name].version != version for name, version in SDK_VERSIONS.items()):
        raise ValueError("SDK_PINNED_DISTRIBUTIONS_REQUIRED")
    roots = [directory / name for name in SDK_PACKAGES]
    roots += [directory / str(installed[name]._path.name) for name in SDK_VERSIONS]
    result = []
    for root in roots:
        if not root.exists() or root.is_symlink():raise ValueError("SDK_PACKAGE_MISSING_OR_LINKED")
        for source in sorted(root.rglob("*")) if root.is_dir() else [root]:
            if source.is_symlink():raise ValueError("SDK_LINK_FORBIDDEN")
            if not source.is_file() or "__pycache__" in source.parts or source.suffix == ".pyc":continue
            if source.suffix in (".pyd", ".so", ".dll", ".exe"):raise ValueError("SDK_MUST_BE_PURE_PYTHON")
            result.append((source.relative_to(directory).as_posix(), source))
    return result


def build(destination, sdk_dir=None):
    destination = Path(destination).resolve()
    if not destination.is_relative_to((ROOT / ".local").resolve()):
        raise ValueError("Output must remain under ignored .local")
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(str(destination) + ".manifest.json")
    if manifest_path.exists():raise ValueError("PACKAGE_MANIFEST_ALREADY_EXISTS")
    paths = [("dr_precheck/" + name, ROOT / "aws/lambda/dr_precheck" / name) for name in FILES]
    paths += [("dr_preflight_contract/" + name, ROOT / "scripts/dr_preflight_contract" / name) for name in PREDICATE_FILES]
    if sdk_dir is not None:paths += sdk_files(sdk_dir)
    fingerprints = {}
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for destination_name, source in paths:
            info = zipfile.ZipInfo(destination_name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            raw = source.read_bytes()
            archive.writestr(info, raw)
            fingerprints[destination_name] = hashlib.sha256(raw).hexdigest()
    sha = hashlib.sha256(destination.read_bytes()).hexdigest()
    manifest = {"schema_version": "labbit.dr.lambda-package.v1", "sha256": sha,
                "sdk_vendored": sdk_dir is not None, "sdk_versions": SDK_VERSIONS if sdk_dir is not None else {},
                "source_sha256": fingerprints}
    with manifest_path.open("x", encoding="utf-8", newline="\n") as handle:json.dump(manifest, handle, indent=2, sort_keys=True)
    return {"archive": str(destination), "sha256": sha, "manifest": str(manifest_path), "sdk_vendored": sdk_dir is not None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/dr-precheck-lambda.zip")
    parser.add_argument("--sdk-dir", type=Path, help="Pinned pure Python dependencies installed from requirements-dr-lambda.txt")
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.sdk_dir)))
