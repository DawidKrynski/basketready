#!/usr/bin/env python3
"""Serial, seeded offline benchmarks. JSON goes to stdout; no database is used."""
import argparse
import gc
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import sys
import time
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/python'))
from basketready.demo import AS_OF, HORIZON, SCENARIOS, scenario, stress_snapshot
from basketready.packdemand import expand
from basketready.packplan import allocate, plan
from basketready.packprojection import enrich
from basketready.simulation import simulate


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    separators=(',', ':'), default=str).encode()).hexdigest()


def measure(name, operation, repeats):
    expected = digest(operation())
    elapsed, cpu = [], []
    for _ in range(repeats):
        gc.collect()
        start, process_start = time.perf_counter(), time.process_time()
        result = operation()
        cpu.append(time.process_time() - process_start)
        elapsed.append(time.perf_counter() - start)
        if digest(result) != expected:
            raise RuntimeError(f'{name}: repeated evaluation changed its result')
        del result
    gc.collect()
    tracemalloc.start()
    try:
        traced = operation()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if digest(traced) != expected:
        raise RuntimeError(f'{name}: memory measurement changed its result')
    return dict(case=name, digest=expected, repeats=repeats,
        medianSeconds=round(statistics.median(elapsed), 6),
        minSeconds=round(min(elapsed), 6), maxSeconds=round(max(elapsed), 6),
        medianCpuSeconds=round(statistics.median(cpu), 6),
        peakPythonMiB=round(peak / 1024**2, 3))


def bounded_integer(minimum, maximum):
    def parse(value):
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError('Expected an integer')
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f'Expected {minimum}..{maximum}')
        return number
    return parse


def positive_float(value):
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError('Expected a positive finite number')
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError('Expected a positive finite number')
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--orders', nargs='+', type=bounded_integer(1, 10000), default=[250, 1000, 2500])
    parser.add_argument('--repeats', type=bounded_integer(1, 7), default=3)
    parser.add_argument('--lots-per-component', type=bounded_integer(1, 64), default=8)
    parser.add_argument('--seed', type=int, default=1729)
    parser.add_argument('--max-seconds', type=positive_float,
                        help='Optional per-case median wall-time budget; failure exits 1')
    parser.add_argument('--max-peak-mib', type=positive_float,
                        help='Optional per-case traced Python memory budget; failure exits 1')
    parser.add_argument('--skip-scenarios', action='store_true')
    parser.add_argument('--full-load', action='store_true',
                        help='Also measure full decision evaluation at each requested order count')
    args = parser.parse_args(argv)
    results = []
    for size in args.orders:
        data = stress_snapshot(orders=size, lots_per_component=args.lots_per_component, seed=args.seed)
        before = digest(data)
        # A separate store forecast per order exercises bucket cardinality,
        # rather than hiding repeated scans behind only three product buckets.
        forecast_data = dict(data,
            orders=[dict(row, location=f'LOAD-STORE-{i}') for i, row in enumerate(data['orders'])],
            forecast=[dict(uid=f'LOAD-BUCKET-{i}', basket=row['basket'],
                location=f'LOAD-STORE-{i}', start=AS_OF, days=HORIZON + 1, qty=row['qty'] + 8)
                for i, row in enumerate(data['orders'])])
        forecast_before = digest(forecast_data)
        cases = [('allocate', data, lambda: allocate(data, AS_OF, HORIZON)),
                 ('plan-no-options', data, lambda: plan(data, AS_OF, HORIZON, with_options=False)),
                 ('forecast', forecast_data, lambda: expand(forecast_data, AS_OF, data['demandHorizon']))]
        if args.full_load:
            cases.append(('full-plan', data, lambda: enrich(data, plan(data, AS_OF, HORIZON))))
        for label, snapshot, operation in cases:
            result = measure(f'{label}/{size}', operation, args.repeats)
            result.update(orders=size, lots=len(snapshot['lots']), forecastBuckets=len(snapshot.get('forecast', [])))
            results.append(result)
        if digest(data) != before or digest(forecast_data) != forecast_before:
            raise RuntimeError('Evaluation mutated the stress snapshot')
    if not args.skip_scenarios:
        for name in SCENARIOS:
            data = scenario(name)
            before = digest(data)
            cases = [('full-plan', lambda: enrich(data, plan(data, AS_OF, HORIZON))),
                     ('simulate-none', lambda: simulate(data, AS_OF, data['demandHorizon'], 'none')),
                     ('simulate-recommended', lambda: simulate(data, AS_OF, data['demandHorizon'], 'recommended'))]
            for label, operation in cases:
                results.append(measure(f'{label}/{name}', operation, args.repeats))
            if digest(data) != before:
                raise RuntimeError(f'{name}: evaluation mutated the scenario')
    failures = []
    for row in results:
        if args.max_seconds and row['medianSeconds'] > args.max_seconds:
            failures.append(row['case'] + ': time budget exceeded')
        if args.max_peak_mib and row['peakPythonMiB'] > args.max_peak_mib:
            failures.append(row['case'] + ': memory budget exceeded')
    print(json.dumps(dict(schemaVersion=1, seed=args.seed, workers=1, asOf=AS_OF,
        python=platform.python_version(), system=platform.system(), machine=platform.machine(),
        notes=['One warm-up; timed repeats exclude hashing and memory instrumentation.',
               'Memory is a separate tracemalloc run, not process RSS.',
               'No database, HTTP, browser, or concurrent request latency is measured.'],
        results=results, failures=failures), indent=2, allow_nan=False))
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())
