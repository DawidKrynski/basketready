# DRAFT: KPI listing for a custom data object calls a nonexistent ApiImpl class

Status: local draft, not submitted. Classification: Product bug. Severity: Medium.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/b9-custom-kpi-listing.sh
```

Create one custom numeric object with scmodel. Insert one row with amount 7 using scdata. Define and build a minimal cube, register a raw KPI over it, then read values and listings.

## Expected

Return the one source row from the listing, consistent with the successful KPI value of 7.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB92348282
CONTROL custom KPI value: ACTUAL HTTP 200
{"kpiName":"SCOB92348282","values":[{"label":"kpi","value":7}]}
EXPECTED: KPI listing returns the one custom record used to compute its value.
ACTUAL HTTP 500
{
	"errors":[ {
			"code":5002,
			"domain":"%ObjectErrors",
			"error":"ERROR #5002: ObjectScript error: <CLASS DOES NOT EXIST>GetKpiListing+10^SC.Core.API.KPI.KpiApiImpl.1 *SC.Core.API.Data.SCOB92348282ApiImpl",
			"id":"ObjectScriptError",
			"params":["&lt;CLASS DOES NOT EXIST&gt;GetKpiListing+10^SC.Core.API.KPI.KpiApiImpl.1 *SC.Core.API.Data.SCOB92348282ApiImpl"
			]
		}
	],
	"summary":"ERROR #5002: ObjectScript error: &lt;CLASS DOES NOT EXIST&gt;GetKpiListing+10^SC.Core.API.KPI.KpiApiImpl.1 *SC.Core.API.Data.SCOB92348282ApiImpl"
}
REPRODUCED B9
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB972330767
CONTROL custom KPI value: ACTUAL HTTP 200
{"kpiName":"SCOB972330767","values":[{"label":"kpi","value":7}]}
EXPECTED: KPI listing returns the one custom record used to compute its value.
ACTUAL HTTP 500
{
	"errors":[ {
			"code":5002,
			"domain":"%ObjectErrors",
			"error":"ERROR #5002: ObjectScript error: <CLASS DOES NOT EXIST>GetKpiListing+10^SC.Core.API.KPI.KpiApiImpl.1 *SC.Core.API.Data.SCOB972330767ApiImpl",
			"id":"ObjectScriptError",
			"params":["&lt;CLASS DOES NOT EXIST&gt;GetKpiListing+10^SC.Core.API.KPI.KpiApiImpl.1 *SC.Core.API.Data.SCOB972330767ApiImpl"
			]
		}
	],
	"summary":"ERROR #5002: ObjectScript error: &lt;CLASS DOES NOT EXIST&gt;GetKpiListing+10^SC.Core.API.KPI.KpiApiImpl.1 *SC.Core.API.Data.SCOB972330767ApiImpl"
}
REPRODUCED B9
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

Drill-through fails for a supported custom object even though its data endpoint and Business KPI values work. Users cannot inspect the records behind a custom KPI.

## Suggested fix

Dispatch custom-object listings through the generic custom data API implementation instead of assuming that `SC.Core.API.Data.<Object>ApiImpl` exists.

## Workaround

Query the generated custom scdata collection directly and apply the corresponding KPI filters in the caller.

## Scope and references

The cube and helper are minimal test fixtures installed over Atelier; no BasketReady classes or CrunchCo data are installed. The script removes rows, KPI, cube, generated classes, custom model and its residual OpenAPI definition.
