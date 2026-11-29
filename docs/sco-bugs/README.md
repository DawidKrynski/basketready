# SCO CE reproduction drafts

Local drafts only. No issue, comment, pull request or bonus claim has been submitted.
Application code is unchanged. All checks use a dedicated, initially empty SCO CE
2026.1-1.7.3 instance, without BasketReady or CrunchCo data.

## File these two first

| Rank | Draft | Why |
| --- | --- | --- |
| 1 | [B1: empty percentage denominator](b1-empty-percentage.md) | A valid KPI and an ordinary empty filter produce a deterministic DIVIDE/500. One inventory row is enough. No custom model or workflow is needed. |
| 2 | [B9: custom-object KPI listing](b9-custom-kpi-listing.md) | A supported custom model has working CRUD and a working KPI value, but drill-through calls a class that does not exist. The successful value is a useful control. |
| 3 | [B7: missing closure audit fields](b7-missing-close-audit.md) | Ordinary manual closure leaves both closeTime and resolutionUser absent. Small reproduction and meaningful audit/analytics impact. |

B3 appears to belong to the already-known SC-2643 family in the official
Workbench reference. D2 overlaps B3. Do not count those as independent discoveries.
B5/B13 are low-impact validation/status defects. B6 has a reproducible orphan,
but retention intent deserves maintainer confirmation. Documentation corrections
are useful, but their eligibility for the product-bug bonus is not established.

## Contest reporting route

Checked on 2026-11-29:

- [Contest 50](https://openexchange.intersystems.com/contest/50) lists the first
  reproducible SCO bug for 2 points and the second for 1 point. These costs are
  present in the page's server-rendered `ng-state` contest data, bonus IDs 800/801.
  The descriptions contain no reporting URL. Its general instructions say the
  detailed technology-bonus announcement is still forthcoming.
- The [Holiday Rush announcement](https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain)
  also says detailed bonus requirements will be announced closer to the start.
  It requires a Bonus Table in the application README and directs questions to
  the announcement's comments. It does not designate a SCO bug tracker.
- The [September 2026 bonus rules](https://community.intersystems.com/post/technology-bonuses-intersystems-programming-contest-build-your-own-management-portal)
  require reproducible reports and award 2 + 1 points. Their reporting link goes
  to [the Embedded Python issue repository](https://github.com/intersystems-community/python-bugreports),
  which is technology-specific and is not a justified destination for SCO bugs.
- The [2024 bonus rules](https://community.intersystems.com/post/technology-bonuses-intersystems-bringing-ideas-reality-contest)
  likewise require an issue with reproduction steps. This supports the expected
  report format, not a SCO reporting destination.

**The official SCO submission destination is not yet established by the published
rules.** After the organizer publishes it, check for duplicates, submit the two
approved drafts there, and link the resulting issues in the Bonus Table. If it
remains unspecified, request the destination in the official announcement's
comments before submitting. That request and every public report still need
approval of their exact text. No message has been sent as part of this work.
Bonus eligibility and credit remain the organizers' decision.

## Reverification of the original candidates

Classification is deliberately narrower than the original notes. A reproducible
symptom is not automatically proof that every original explanation is correct.

| ID | Classification | Fresh-instance result |
| --- | --- | --- |
| B1 | Product bug | Empty product slice returns HTTP 500 with DIVIDE; nonempty control returns 100%. [Draft](b1-empty-percentage.md). |
| B2 | Cannot establish a product bug | The numerical behavior is reproduced: raw 1/base 3 is reported as 34. The sources checked do not promise fractional precision or a rounding rule. Treat this as an undocumented presentation policy, not a bonus claim. Exact inputs remain in details. |
| B3 | Product bug, likely known family | Unknown bare measure is stored with 200 and evaluation raises INVALID OREF/500. MDX-qualified measure has the same defect family (D2). Unknown expandDimension is silently ignored with 200; no separate claim is made for that behavior. [Draft](b3-invalid-measure.md). |
| B4 | Cannot reproduce | Expansion returns one member for one product with two inventory rows; no doubled member. The original larger-data result is not promoted to a report. This narrow negative check does not establish that every hierarchy/history is safe. |
| B5 | Product bug, missing fields only | Missing impact fields produce misleading 404 with empty object/UID text. A complete duplicate UID instead returns a clear 400, so the duplicate subclaim is rejected. [Draft](b5-missing-impact-fields.md). |
| B6 | Product bug, narrow lifecycle inconsistency | DELETE returns 200 and GET then returns 404, but IssueAnalysis retains the deleted numeric parent ID. Standalone reproduction isolates a failed analysis; intentional retention remains a triage question. [Draft](b6-orphan-analysis.md). |
| B7 | Product bug | Manual closure omits closeTime and resolutionUser. An additional native workflow probe also reached closed/bpl without either field. [Draft](b7-missing-close-audit.md). |
| B8 | Product bug | Missing target process is recorded as failed, then OnError itself raises UNDEFINED for issueAnalysisObj. [Draft](b8-analysis-error-handler.md). |
| B9 | Product bug | Custom KPI value is 7, but listing returns CLASS DOES NOT EXIST/500. [Draft](b9-custom-kpi-listing.md). |
| B10 | Cannot reproduce as stated | Direct deletion of the custom class plus updatecustomapi leaves no collection path in the spec and the route returns 404. A stale object schema definition remains. Direct class deletion is not a supported model-deletion API, so no product-bug report is proposed for that residue. The test cleanup removes only its own residual schema. |

B2/B4/B5 duplicate/B10/D7 observations are repeatable with
[`check-candidate-controls.sh`](../../scripts/sco-bugs/check-candidate-controls.sh).
B11 (NULL arithmetic in a loader) and B12 (fixed business thresholds) are outside
the requested B1-B10 scope and are not claimed as new bugs.

## Documentation mismatches

The numbered IDs correspond to section G of the supplied reference. The current
2026.1 documentation was fetched during this investigation, not assumed from the
old notes. Each confirmed correction has a standalone script and draft.

| ID | Classification | Finding |
| --- | --- | --- |
| D1 | Documentation bug | The complete KPI example uses percent, which returns 400; percentage succeeds. [Draft](d1-percent-example.md). |
| D2 | Documentation bug, overlaps B3 | MDX-qualified measure notation fails, while the bare name succeeds. [Draft](d2-mdx-measure-documentation.md). |
| D3 | Documentation bug | resolutionService is rejected; analysisService is accepted. [Draft](d3-resolution-service-field.md). |
| D4 | Documentation bug | UpdateKPIssue and SingleIssueSS do not exist; the installed names and queue/run flow differ. [Draft](d4-task-class-names.md). |
| D5 | Documentation bug | scbi issue-read path and namespace-free KPI example paths return 404; corrected paths work. [Draft](d5-incorrect-api-paths.md). |
| D6 | Documentation bug, purchase cubes only | PurchaseOrder/PurchaseOrderLine cubes are absent from the shipped inventory. ProductInventoryCube exists; generic wording Inventory alone is not an exact-name defect. [Draft](d6-documented-cube-inventory.md). |
| D7 | Works as designed | PUT is not promised to be upsert or a partial update. Missing target returns 404; omitted uid on issue/custom object returns 400; PATCH succeeds. No report. |
| D8 | Documentation bug with runtime impact | Tutorial-style analysis completes without preserving assigned fields; explicit binding to request.issueAnalysisId fixes it. The separate context= XML claim was not found in current downloaded text/code and is not reported. [Draft](d8-tutorial-analysis-context.md). |
| D9 | Documentation bug | The close example omits a body although the endpoint requires JSON; {} succeeds. [Draft](d9-close-body-required.md). |

## Findings outside section G

| ID | Classification | Finding |
| --- | --- | --- |
| B13 | Product bug, low severity | Missing required metadata on a custom-model attribute returns HTTP 500 with a validation message, instead of a client-error status. [Draft](b13-model-validation-status.md). |
| D10 | Documentation bug | valueType is described as optional with default raw, but omission returns 400; explicit raw succeeds. [Draft](d10-missing-value-type-default.md). |

These are the two additional findings. Neither is ranked ahead of B1/B9.

## Reproduction environment

Image tag: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
RepoDigest and image ID from `docker image inspect`:
`sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
Architecture: amd64. Runtime: IRIS 2026.1.0.234.1com. Namespace: SC.

[`compose.yaml`](../../scripts/sco-bugs/compose.yaml) uses the same SCO and gateway
images/settings as the [official compose](https://github.com/intersystems-community/sco-community-setup-example/blob/main/docker-compose.yml),
with isolated loopback ports, an isolated project name and no application
initializer. SCO data lives in this disposable container's writable layer instead
of the official host durable-data mount. It is not a modified SCO image.

From this worktree:

```bash
BR_WEB_PORT=52784 BR_SUPERSERVER_PORT=1984 \
  docker compose -f scripts/sco-bugs/compose.yaml up -d
```

The fresh image's initial forced-password-change flag must be resolved before
Basic authentication works. For this local disposable stack, the following
changes only the initial SuperUser flag, without printing or changing its password:

```bash
BR_WEB_PORT=52784 BR_SUPERSERVER_PORT=1984 \
  docker compose -f scripts/sco-bugs/compose.yaml exec -T sco \
  iris session IRIS -U %SYS <<'OS'
set p("ChangePassword")=0
write ##class(Security.Users).Modify("SuperUser",.p),!
halt
OS
```

Use existing authenticated credentials via `SCO_USERNAME` and `SCO_PASSWORD`.
Set `SCO_BASE_URL` to the web origin (default `http://127.0.0.1:52784`).
No script reads a credential file. No credential is printed in a transcript.
Each script can be copied and run alone, with Bash 4+ and curl; there is no shared
shell library, Python, jq, Docker dependency or application prerequisite on the
reproduction client.

```bash
export SCO_BASE_URL=http://127.0.0.1:52784
# Export SCO_USERNAME and SCO_PASSWORD from your configured test credentials.
bash scripts/sco-bugs/b1-empty-percentage.sh
bash scripts/sco-bugs/b9-custom-kpi-listing.sh

# Run all cases serially, twice, on the same disposable namespace.
for round in 1 2; do
  for script in scripts/sco-bugs/*.sh; do
    bash "$script" || exit
  done
done
```

Scripts print EXPECTED/ACTUAL and use exit 0 to mean that the stated observation
was reproduced. Nonzero means setup, observation or cleanup differed. They use
unique per-run IDs and EXIT/INT/TERM cleanup. Business rows are created through
scdata; model and KPI definitions use their native REST APIs. Cube/BPL fixtures
are installed using Atelier. SCO has no cube-build REST endpoint, so a temporary
SQL-callable helper invokes the native cube builder and is deleted afterwards.

Run serially against disposable data: native cube rebuilds and issue scheduler
ticks are intentional. D8 briefly adds its own production item, removes only
that item, and calls UpdateProduction. It does not restart the machine or the
production. Analyses and scenarios owned by a reproduction are explicitly
cleaned, including the B6 orphan. Normal platform event logs/message traces are
retained as runtime audit records, not globally purged. The custom-model cleanup
also prunes its own stale OpenAPI schema and leaves other definitions alone.

## Verification and limits

- 17 standalone reproductions plus 1 candidate-control script, each run twice:
  36 expected outcomes, 0 observation failures. D8 was rerun twice after fixing
  explicit deletion of its production configuration row; those final transcripts
  replace the earlier D8 transcripts in its report.
- `for f in scripts/sco-bugs/*.sh; do bash -n "$f" || exit; done`: all 18 passed.
- Each draft contains both complete result transcripts, including run IDs,
  response statuses/bodies, controls and cleanup outcome.

The final two-series results and cleanup audit are recorded below. Each report
embeds both exact HTTP transcripts, including the successful control responses.
Only response CRLF formatting is normalized by Markdown.

- Pure tests: 71 passed with `uvx pytest -q tests`. UV cache/tool paths and pytest
  cache were redirected to the ignored scratch directory because the default
  cache locations were read-only in this environment.
- Application smoke: `BR_BASE_URL=http://127.0.0.1:52784 bash tests/smoke.sh`
  exits 1 after its readiness window because `/api/basketready/v1/summary` returns
  404. That is the required absence of BasketReady, not a claim that application
  acceptance passed. Installing the app to make that smoke pass would invalidate
  the plain-instance requirement.
- Reproduction scripts, drafts, compose and gateway fixtures are the only new
  deliverables. No application files were changed and no commit was made.
- The test stack is left running on 127.0.0.1:52784 / 1984. Other stacks were not
  modified. Reports are draft observations, not maintainer-confirmed tickets.

Final cleanup audit (after the corrected D8 runs): zero reproduction/application
classes, zero reproduction production items, zero KPIs, products, locations,
inventory records, issues, analyses and scenarios. No custom cube or custom
OpenAPI schema remains. The native KPI API returns HTTP 200; the absent
BasketReady summary returns HTTP 404.

Docker currently labels SCO unhealthy because `iris qlist IRIS` reports `alert`;
its health script rejects that state. The instance is running and its APIs are
responsive. The message log contains the intentionally reproduced REST errors
and the resulting alert-notification suppression. The gateway is healthy.
Those diagnostic logs were preserved, and health reporting was not disabled.

Exact pure-test command used:

```bash
PYTHONDONTWRITEBYTECODE=1 \
UV_CACHE_DIR="$PWD/scripts/sco-bugs/.scratch/uv" \
UV_TOOL_DIR="$PWD/scripts/sco-bugs/.scratch/uv-tools" \
PYTEST_ADDOPTS='-o cache_dir=scripts/sco-bugs/.scratch/pytest' \
  uvx pytest -q tests
# 71 passed in 0.39s
```
