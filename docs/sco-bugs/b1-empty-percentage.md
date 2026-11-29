# DRAFT: Percentage KPI with an empty filtered denominator raises DIVIDE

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
bash scripts/sco-bugs/b1-empty-percentage.sh
```

Create a location, product and inventory row with quantity 3 through scdata. Build ProductInventoryCube. Create a percentage Business KPI using totalQuantity and a product dimension. Check the existing product (100%), then filter on a nonexistent product.

## Expected

Return a documented empty/null result, or a controlled client error for an undefined percentage. Do not throw an internal exception. This report does not assume that 0/0 should be numerically zero.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB14624021
CONTROL nonempty filter: ACTUAL HTTP 200
{"kpiName":"SCOB14624021","kpiFilter":[{"dimension":"product","value":"SCOB14624021"}],"values":[{"label":"kpi","value":100,"details":{"rawValue":3,"baseValue":3}}]}
EXPECTED: an empty/null percentage or a documented client error, never HTTP 500.
ACTUAL HTTP 500
{
	"errors":[ {
			"code":5002,
			"domain":"%ObjectErrors",
			"error":"ERROR #5002: ObjectScript error: <DIVIDE>ConstructKpiValueResponse+20^SC.Core.API.KPI.KpiApiImpl.1",
			"id":"ObjectScriptError",
			"params":["&lt;DIVIDE&gt;ConstructKpiValueResponse+20^SC.Core.API.KPI.KpiApiImpl.1"
			]
		}
	],
	"summary":"ERROR #5002: ObjectScript error: &lt;DIVIDE&gt;ConstructKpiValueResponse+20^SC.Core.API.KPI.KpiApiImpl.1"
}
REPRODUCED B1
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB151121944
CONTROL nonempty filter: ACTUAL HTTP 200
{"kpiName":"SCOB151121944","kpiFilter":[{"dimension":"product","value":"SCOB151121944"}],"values":[{"label":"kpi","value":100,"details":{"rawValue":3,"baseValue":3}}]}
EXPECTED: an empty/null percentage or a documented client error, never HTTP 500.
ACTUAL HTTP 500
{
	"errors":[ {
			"code":5002,
			"domain":"%ObjectErrors",
			"error":"ERROR #5002: ObjectScript error: <DIVIDE>ConstructKpiValueResponse+20^SC.Core.API.KPI.KpiApiImpl.1",
			"id":"ObjectScriptError",
			"params":["&lt;DIVIDE&gt;ConstructKpiValueResponse+20^SC.Core.API.KPI.KpiApiImpl.1"
			]
		}
	],
	"summary":"ERROR #5002: ObjectScript error: &lt;DIVIDE&gt;ConstructKpiValueResponse+20^SC.Core.API.KPI.KpiApiImpl.1"
}
REPRODUCED B1
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

A dashboard fails when a user selects a product or slice with no inventory. Empty slices occur during normal stock changes.

## Suggested fix

Check the denominator before division in ConstructKpiValueResponse and define a consistent empty-result contract.

## Workaround

Request raw numerator and denominator values separately and handle a zero denominator in the caller.

## Scope and references

No custom model or application code is required. The temporary helper only builds the native cube. The successful nonempty control rules out an invalid KPI definition.
