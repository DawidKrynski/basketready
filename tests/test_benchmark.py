"""Exercise the bounded offline benchmark entrypoint and optional budget exits."""
import importlib.util
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('budget', ['--max-seconds', '--max-peak-mib'])
def test_budget_comparison_preserves_measurement_precision(monkeypatch, capsys, budget):
    spec = importlib.util.spec_from_file_location('offline_benchmark', ROOT / 'scripts/benchmark.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ticks = itertools.cycle((0.0, 0.0000004))
    monkeypatch.setattr(module.time, 'perf_counter', lambda: next(ticks))
    monkeypatch.setattr(module.tracemalloc, 'get_traced_memory', lambda: (1, 1))
    assert module.main(['--orders', '1', '--repeats', '1', '--skip-scenarios', budget, '0.0000001'])
    payload = json.loads(capsys.readouterr().out)
    assert len(payload['failures']) == 3
    assert all(row['medianSeconds'] == pytest.approx(0.0000004) for row in payload['results'])
    assert all(row['peakPythonMiB'] == 1 / 1024**2 for row in payload['results'])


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
