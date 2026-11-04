"""Private CSI URI -> verified libpq files inside an EKS Job's memory volume.

No AWS calls, DB calls, or credential output. This file is also a Job init script.
"""
import argparse
import os
from pathlib import Path
import re
import ssl
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit


def prepare(dsn_path, output, host, database, user, ca_path, local_forward_port=None):
    if local_forward_port is not None and (type(local_forward_port) is not int or not 1024 <= local_forward_port <= 65535):
        raise ValueError("Use a reviewed unprivileged local forwarding port")
    ca = Path(ca_path)
    ssl.create_default_context(cafile=str(ca))  # Reject malformed CA bundles before any DB contact.
    uri = urlsplit(Path(dsn_path).read_text(encoding="utf-8").strip())
    options = parse_qsl(uri.query, keep_blank_values=True, strict_parsing=True)
    if (uri.scheme != "postgresql" or uri.hostname != host or uri.port not in (None, 5432)
            or unquote(uri.path) != "/" + database or unquote(uri.username or "") != user
            or uri.password is None or uri.fragment
            or len({key for key, _ in options}) != len(options)
            or any(key not in {"sslmode", "sslrootcert", "connect_timeout", "application_name"}
                   for key, _ in options)):
        raise ValueError("CSI DSN does not match the reviewed target/URI contract")
    password = unquote(uri.password)
    if any("\n" in value or "\r" in value or "\x00" in value
           for value in (host, database, user, password, str(ca))):
        raise ValueError("Multiline connection fields are forbidden")
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,62}", database + "") or not re.fullmatch(
            r"[a-zA-Z_][a-zA-Z0-9_]{0,62}", user):
        raise ValueError("Use the reviewed SQL database/user identifiers")
    tls = {"sslmode": "verify-full", "sslrootcert": str(ca), "connect_timeout": "5",
           "application_name": "LBT57-eks-db-job"}
    connection = urlunsplit(("postgresql", f"{quote(user, safe='')}:{quote(password, safe='')}@{host}:5432",
                            "/" + database, urlencode(tls), ""))
    client_port = str(local_forward_port or 5432)
    service = (f"[lbt57]\nhost={host}\nport={client_port}\ndbname={database}\nuser={user}\n"
               + ("hostaddr=127.0.0.1\n" if local_forward_port else "")
               + "\n".join(f"{key}={value}" for key, value in tls.items()) + "\n")
    def escape(value):
        return value.replace("\\", "\\\\").replace(":", "\\:")
    passfile = ":".join(escape(value) for value in (host, client_port, database, user, password)) + "\n"
    values = {"pg_service.conf": service, "pgpass": passfile}
    if not local_forward_port:
        values["migration-dsn"] = connection
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    if any((folder / name).exists() for name in values):
        raise FileExistsError("Private connection files already exist; do not mix runs")
    old = os.umask(0o077)
    try:
        for name, content in values.items():
            with (folder / name).open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
            (folder / name).chmod(0o600)
    finally:
        os.umask(old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn-file", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--ca", required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--local-forward-port", type=int, help="Optional SSM loopback tunnel; keeps real RDS TLS hostname")
    args = parser.parse_args()
    try:
        prepare(args.dsn_file, args.output, args.host, args.database, args.user, args.ca, args.local_forward_port)
    except (ValueError, OSError, ssl.SSLError):
        parser.exit(1, "Private connection preparation failed; no credentials are printed.\n")


if __name__ == "__main__":
    main()
