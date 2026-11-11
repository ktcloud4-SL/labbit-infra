"""Verify committed synthetic handoff input/output pairs without cloud access."""
import json
from pathlib import Path
from offline_runner import evaluate, load_input


def main():
    examples = Path(__file__).parent / 'examples'
    for name in ('prepared', 'source_mismatch', 'identity_unavailable', 'evidence_missing'):
        actual = evaluate(load_input(examples / f'{name}.input.json'),
                          now_utc='2026-11-10T05:05:00Z', max_age_seconds=300)
        expected = json.loads((examples / f'{name}.expected.json').read_text(encoding='utf-8'))
        if actual != expected or actual.get('execution_gate') != 'HOLD':
            raise SystemExit(f'{name}: output mismatch')
        print(f'{name}: PASS (offline only; execution HOLD)')


if __name__ == '__main__':
    main()
