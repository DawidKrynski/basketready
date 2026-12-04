# The Monday model

## Resilience and performance checks

The current offline audit passes **408 Python tests** (160 before the changes)
and **14 HTTP client tests**. The four [disruption demonstrations](judges-script.md#four-reproducible-disruption-demonstrations)
are generated inputs with independently specified totals, not stored planner
answers. Their JSON fixtures reproduce exactly from `basketready.demo.scenario`.

Confirmed defects and corrections:

| Trigger | Previous consequence | Current behavior |
| --- | --- | --- |
| Stock at another warehouse | Local shortage could disappear; component card included remote units | Allocation, shortage attribution and component cards respect order locations; `eligibleByLocation` exposes the split |
| Alternate has a different quantity | Original recipe quantity was consumed | Alternate quantity is used and combined with an existing ingredient |
| Duplicate receipt/order/forecast IDs | Dictionary entries could overwrite independent demand or stock | Duplicate and generated-ID collisions are rejected before allocation |
| Negative reservation, shipment or disposition; NaN/Inf; overflow | Invented availability, non-JSON values or arithmetic exceptions | Invalid numeric source data is rejected, with HTTP 422 through both Python and REST adapters |
| Tiny recipe quantity or binary fraction | Fixed epsilon could invent capacity or lose a whole basket | One representational-step capacity correction preserves `.3/.1 = 3` and never allocates from zero stock |
| Conflicting policies or more than ten saved policies | Different precedence could share a version or load in the wrong order | Version includes policy sequence; persisted `P-N` records use numeric order |
| Ended humidity hold or future allocation | Recovery stayed blocked or a required purchase could be reduced | Hold end date and effective allocation date are honored |
| Simulation window cuts a forecast bucket | Orders after the window were removed before consuming forecast | The full bucket's orders consume forecast before clipping the simulation |
| Zero-day horizon, invalid route/type or calendar overflow | Wrong horizon or unnecessary state access | Parameters are checked before planning and issue synchronization |
| Truncated or stale plan/simulation cache | Partial data or exceptions could reach the caller | Required structure, metrics, version and simulation days are checked; invalid cache is rebuilt |
| Successful HTTP response contains broken or non-object JSON | Empty data reached the screen | Client reports an explicit error and preserves conflict/validation statuses; uncertain POSTs are not retried automatically |

Performance changes replace per-order scans of all lots with location/component
pools and FEFO cursors. Forecast consumption uses indexed order dates and prefix
sums, and expands only intersecting days. Dispositions are aggregated in one pass;
simulation receipt costs use an index. Identical option actions share results
within one plan only. The regression with ten blockers performs **3 rather than
21** current-horizon allocations and returns the same complete result as an
uncached run. No mutable cache is shared between plans.

Run all checks without a database or browser:

```bash
python -m pytest -q tests
node --experimental-strip-types web/tests/api.test.mjs
python scripts/demo-scenarios.py --full
python scripts/benchmark.py --orders 250 1000 2500 --repeats 3 --full-load
```

The stress suite checks each lot's quantity conservation, recipe completeness,
reservation protection, shelf life, holds, receipt dates and warehouse isolation.
Twenty seeded small warehouses are compared to an independent unit-at-a-time
oracle. Three 1,000-order workloads, shuffled physical row order and three separate
process hash seeds check repeatability. Complexity regressions count operations,
not machine-dependent milliseconds. Decision tests cover completed/pending retries,
busy locks, lock release after failure and rejection of a second pending decision.
Those use substituted database objects, not concurrent live transactions.

Observed Linux x86_64 / Python 3.13 measurements, seed 1729, one worker, one
warm-up and median of three executions. Each full plan recalculates its options;
these are not persisted-cache hits. The normal load uses ten components and
eight lots per component. Forecast measurement separately uses one store/bucket
per order to expose bucket-count scaling.

| Orders | Allocation | Plan without options | Forecast expansion | Full plan with options | Full-plan peak Python memory |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 250 | 3.14 ms | 5.31 ms | 2.11 ms | 151.36 ms | 2.78 MiB |
| 1,000 | 10.59 ms | 16.26 ms | 8.37 ms | 493.23 ms | 9.45 MiB |
| 2,500 | 25.45 ms | 39.11 ms | 22.17 ms | 1,205.97 ms | 22.44 MiB |

A same-interpreter comparison against the starting revision used 2,500 orders
and 64 lots per component. Allocation fell from **88.54 to 28.51 ms** (3.11x),
the plan without options from **108.08 to 47.07 ms** (2.30x), forecast expansion
from **228.49 to 23.14 ms** (9.88x), and the full plan from **4,745.82 to
1,357.19 ms** (3.50x). Packed volume and expanded demand matched. These are local
observations, not latency guarantees or service-level measurements.

The benchmark checks stable output hashes and unchanged inputs. It reports
wall/CPU time and a separate `tracemalloc` peak, not process RSS. JSON goes to
stdout. Optional `--max-seconds` and `--max-peak-mib` enforce explicit budgets
with exit status 1; default tests do not fail on wall-clock variability. Load,
repeats and lot count are bounded, and execution is serial. `--full-load` adds
the expensive decision evaluation; without it, large cases omit options while
the four small scenarios still cover full plans and both simulation policies.

Changes are in `packplan.py`, `packdemand.py`, `packprojection.py` (allocation,
forecast, economic decisions), `logic.py`, `packdata.py`, `runtime.py`,
`packservice.py`, `simulation.py`, `BasketReady/API/REST.cls` (validation,
normalization, replay and adapters), and `web/src/api.ts` plus regenerated
`web/static` assets (client failures). New inputs and tooling are `demo.py`,
`data/scenarios/`, `scripts/demo-scenarios.py`, `scripts/benchmark.py`, five
dedicated Python test files and `web/tests/api.test.mjs`. CI runs the client
checks alongside the Python suite.

Not measured here: installed IRIS compilation, real HTTP throughput, database
lock contention, native workflow completion, browser rendering or production
latency. Full offline plans exclude native humidity issue integration and SQL.
The 2,500-order full evaluation exceeds one second; it does not establish the
separate warm-cache API target. The static bundle was refreshed with locally
available Vite 8.3.2 and environment-file loading disabled; the pinned dependency
versions were not changed. Browser acceptance and a build with the pinned
toolchain remain integration checks.

## Operational rules

Snapshot: **2026-12-11**. Default plan: **2026-12-14**. Both come from
`BasketReady.Clock`; `asOf` changes only the requested plan. The plan covers today
plus seven days; the headline week contains seven dates. Waste, buying and the
simulation look through **2027-01-31**. Later demand is unknown.

Demand combines open, unshipped sales lines with SCO DemandPlan buckets. Subtract
orders in each product/location/bucket from forecast, floor at zero, and spread
the remainder over bucket days. Orders take priority. Shared FEFO consumes every
recipe atomically. Real baskets and physical actions use whole quantities;
forecast stays fractional internally and never creates reservations. API counts
are nearest integers; documented `expected*` companions preserve expectations.
Money is rounded to cents only at the presentation/economic boundary.

Shelf life must exceed 21 days on the packing date; exactly 21, missing expiry
and humidity holds are excluded. Receipt date is ETA plus rounded-up mean positive
supplier delay, clamped to today for overdue receipts. Expected receipts are
planning supply, never physical picks. Missing inbound shelf life is assumed to
be **90 days from receipt**. Lot cost is quantity-weighted PO-line value across
historical and open purchases; basket sales value comes from sales lines.

Daily waste projection carries unfilled demand forward and records stock unused
when it crosses the 21-day boundary. Waste actions also protect ingredient demand
independently of other shortages, including stock usable after inspection. B/C/D
remove only the floor of the unused, unprotected lot quantity. A pulls up to six
days of demand forward. B assumes **50% of cost** recovery; C assumes **10% of
cost plus $0.02/unit** avoided disposal; both cost **$0.02/unit** handling. D has
zero recovery. Expired or held food has no promotion/donation value. Native
PackDisposition rows preserve raw inventory history. Store acceptance and food
bank eligibility remain human decisions.

Buying covers each ingredient's potential demand, including overdue backlog,
using on-hand and then earlier receipts. Retained PO quantities round up. Each
supplier/component has one Issue, referencing the earliest affected PO and
listing every receipt/PO line. A postpones each PO's listed component lines to
first need (or February 1), preserving later arrivals and unrelated components.
B reduces every listed line, updates native values/statuses and `changeOrderDate`.
C records review of the group. No cancellation fee is assumed. Cash saved is not
profit; potential future expiry savings are not added to it.

Shortages solved by the same expedited PO become one decision with alternatives
and benefit evaluated once for the shared plan. Expedite costs **$75/PO plus
$0.15/unit**, with **one-day** lead time; alternate approval costs **$0.10/unit**;
inspection costs **$0.02/unit**. A recommendation must preserve the full horizon
basket count. Volume-reducing alternatives have an explicit trade-off and require
a manual choice. Each recommendation explains recovery, cost and net dollars.

All decisions rank by recommended net dollars. The engine materiality default is
**$250**, configured through insert-only PackAssumption `decisionMateriality`.
The demo fixture sets **$8,500**: its many suppliers yield 62 material buying groups
at $250, incompatible with fewer than 25 total decisions. This higher demo setting
is explicit, adjustable, and does not change headline exposures. `/pack-plan`
shows ten decisions and full counts; `/decisions` pages all material decisions.
Reviewed and sub-threshold groups remain represented in exposure, not open tasks.
Decision benefits can overlap and must not be summed.

Headline money has separate meanings: existing stock loss at cost, unneeded open
purchase cash, and sales value of complete real orders missing their due date.
There is no combined dollar-risk total. Forecast sales and future inbound losses
are not folded into those fields. See [the contract](api-contract.md).

Native Issues, BPL scenarios and workflow validate an input hash. Native effects,
real-order reservations and retry receipts commit atomically. SCO 1.7.3 can reject
WorkflowActionStatus despite SQL showing a triggered workflow; the guarded
fallback closes the native Issue only for the exact analysis and selected option,
inside that same transaction. `Setup.Run()` keeps
operational state; only `ResetDemo()` restores fixtures. Default plans and both
simulation policies are cached by input version. Warm plan reads target one second.
Simulation re-evaluates actions after earlier choices, applies the same threshold,
and checks the full remaining horizon before acting. Receipts and consumption
count once; only complete real orders earn on-time sales. Its
`netValue = on-time sales + recovery - action costs - expiry loss - disposed cost`
is a scenario comparison, not accounting profit. Cash savings stay separate.
There are no labor limits, transfers, partial-order revenue or post-January demand.
