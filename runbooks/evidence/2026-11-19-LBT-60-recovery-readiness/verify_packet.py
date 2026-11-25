"""Verify the declared local audit inventory, not cloud state or DR authorization."""
from pathlib import Path
import hashlib
import json


def confined(root, name):
    assert isinstance(name, str) and name and '\\' not in name, 'INVALID_PATH'
    relative = Path(name)
    assert not relative.is_absolute() and not relative.drive and ':' not in name and '..' not in relative.parts, 'INVALID_PATH'
    path = (root / relative).resolve()
    assert path.is_relative_to(root), 'PATH_OUTSIDE_REPOSITORY'
    return path


def verify(root=None, packet=None):
    root = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[3]
    packet = Path(packet) if packet is not None else Path(__file__).resolve().parent
    record = json.loads((packet / 'validation.json').read_bytes())
    rows = record['inventory']
    assert len({r['path'] for r in rows}) == len(rows), 'DUPLICATE_INVENTORY_PATH'
    for row in rows:
        path = confined(root, row['path'])
        raw = path.read_bytes()
        assert len(raw) == row['bytes'], 'SIZE_MISMATCH'
        assert hashlib.sha256(raw).hexdigest() == row['sha256'], 'SHA256_MISMATCH'
    for row in record['tested_sources']:
        assert hashlib.sha256(confined(root, row['path']).read_bytes()).hexdigest() == row['sha256']
    print(json.dumps({'scope': 'DECLARED_LOCAL_INVENTORY_ONLY', 'files_verified': len(rows),
                      'execution_gate': 'HOLD', 'recovery_authorized': False}))


if __name__ == '__main__':
    verify()
