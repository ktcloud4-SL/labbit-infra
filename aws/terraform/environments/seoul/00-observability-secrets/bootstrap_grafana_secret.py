"""Initialize only an empty persistent Grafana secret; never rotate or print it."""
import argparse
import getpass
import json
import subprocess
import sys
import warnings

ACCOUNT = "299311846289"
REGION = "ap-northeast-2"
SECRET = "labbit/seoul/grafana-admin"


def aws_json(profile, *args, payload=None):
    command = ["aws", "--profile", profile, "--region", REGION, *args, "--output", "json"]
    result = subprocess.run(command, input=payload, capture_output=True, text=True, timeout=30)
    if result.returncode:
        # AWS error/debug output may contain sensitive request details; do not echo it.
        raise RuntimeError("AWS request failed; inspect account/access and secret metadata separately")
    return json.loads(result.stdout)


def initialize(profile, password_reader=getpass.getpass):
    if aws_json(profile, "sts", "get-caller-identity")["Account"] != ACCOUNT:
        raise RuntimeError("Unexpected AWS account")
    metadata = aws_json(profile, "secretsmanager", "describe-secret", "--secret-id", SECRET)
    if metadata.get("DeletedDate") or metadata.get("Name") != SECRET:
        raise RuntimeError("Secret unavailable or scheduled for deletion")
    if metadata.get("VersionIdsToStages"):
        raise RuntimeError("Secret already has a version; bootstrap will not overwrite or rotate it")
    password = password_reader("AWS Grafana admin password (hidden): ")
    confirmation = password_reader("Confirm password (hidden): ")
    if not password or password != confirmation:
        raise RuntimeError("Empty input or password mismatch; no value written")
    # Credentials travel only in memory/stdin; no argument, env, temp file or Terraform state.
    result = aws_json(profile, "secretsmanager", "put-secret-value", "--secret-id", SECRET,
                      "--secret-string", "file:///dev/stdin",
                      payload=json.dumps({"admin-password": password}))
    return {"initialized": True, "secret": SECRET, "version_created": bool(result.get("VersionId"))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    warnings.simplefilter("error", getpass.GetPassWarning)
    try:
        print(json.dumps(initialize(args.profile)))
    except (RuntimeError, EOFError, KeyboardInterrupt, getpass.GetPassWarning,
            subprocess.TimeoutExpired, OSError, KeyError, ValueError):
        sys.exit("Bootstrap stopped; no credentials printed. Check identity/metadata/input before retrying.")


if __name__ == "__main__":
    main()
