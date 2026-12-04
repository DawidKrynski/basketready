"""Exercise the bounded offline benchmark entrypoint and optional budget exits."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def benchmark(*options):
    return subprocess.run([sys.executable, str(ROOT / 'scripts/benchmark.py'),
        '--orders', '8', '--repeats', '1', '--skip-scenarios', *options],
        cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'),
        capture_output=True, text=True, timeout=30)


def test_benchmark_reports_finite_measurements_and_reproducible_outputs():
    first, second = benchmark(), benchmark()
    assert first.returncode == second.returncode == 0, (first.stderr, second.stderr)
    a, b = json.loads(first.stdout), json.loads(second.stdout)
    assert a['failures'] == [] and a['workers'] == 1
    assert [r['digest'] for r in a['results']] == [r['digest'] for r in b['results']]
    assert [r['case'] for r in a['results']] == ['allocate/8', 'plan-no-options/8', 'forecast/8']
    assert all(r['peakPythonMiB'] > 0 and r['medianSeconds'] >= 0 for r in a['results'])


def test_explicit_memory_budget_failure_keeps_machine_readable_results():
    result = benchmark('--max-peak-mib', '0.000001')
    assert result.returncode == 1, result.stderr
    payload = json.loads(result.stdout)
    assert len(payload['failures']) == 3
    assert len(payload['results']) == 3


@pytest.mark.parametrize('arguments', [
    ('--orders', '0'), ('--orders', '10001'), ('--repeats', '8'),
    ('--lots-per-component', '65'), ('--max-seconds', 'nan'),
    ('--max-peak-mib', 'inf'),
])
def test_excessive_or_invalid_load_is_rejected_before_benchmark(arguments):
    result = benchmark(*arguments)
    assert result.returncode == 2
    assert result.stdout == ''
