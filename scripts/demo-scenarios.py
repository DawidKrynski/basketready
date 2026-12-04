#!/usr/bin/env python3
"""Print repeatable demonstration input or results without changing demo state."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/python'))
from basketready.demo import AS_OF, HORIZON, SCENARIOS, scenario
from basketready.packplan import plan, public_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', choices=SCENARIOS)
    parser.add_argument('--input', action='store_true', help='print planner input instead of calculated results')
    parser.add_argument('--full', action='store_true', help='include public plan with decision options')
    args = parser.parse_args()
    results = []
    for name in (args.scenario,) if args.scenario else SCENARIOS:
        data = scenario(name)
        if args.input:
            results.append(data)
            continue
        result = plan(data, AS_OF, HORIZON, with_options=args.full)
        for field, expected in data['demo']['expectedTotals'].items():
            if abs(result['totals'][field] - expected) > 1e-8:
                raise RuntimeError(f'{name}: {field} expected {expected}, got {result["totals"][field]}')
        output = dict(scenario=data['demo'], totals=result['totals'], planVersion=result['planVersion'])
        if args.full:
            output['plan'] = public_plan(result)
        results.append(output)
    print(json.dumps(results[0] if args.scenario else results, indent=2, sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
