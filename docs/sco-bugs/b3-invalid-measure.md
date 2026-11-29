# DRAFT: Accepted KPI with an unknown measure fails with INVALID OREF on evaluation

Status: local draft, not submitted. Classification: Product bug. Severity: Low to medium.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/b3-invalid-measure.sh
```

Create minimal inventory and build the native cube. POST a raw KPI referring to NoSuchMeasure. Read its value.

## Expected

Reject an invalid measure at definition time or return a controlled client error during evaluation, with an actionable measure or MDX error.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB3728058
EXPECTED: reject an invalid definition or return a useful client error on evaluation.
Definition accepted: ACTUAL HTTP 200
{"name":"SCOB3728058","label":"Reproduction","type":"DeepSee","baseObject":"ProductInventory","status":"Active","issueKpi":false,"deepseeKpiSpec":{"namespace":"SC","cube":"ProductInventoryCube","kpiMeasure":"NoSuchMeasure","valueType":"raw","kpiDimensions":[{"name":"product","cubeDimension":"[productCategory].[H1].[productId]"}]}}
ACTUAL HTTP 500
{
	"errors":[ {
			"code":5002,
			"domain":"%ObjectErrors",
			"error":"ERROR #5002: ObjectScript error: <INVALID OREF>ConstructKpiValueResponse+2^SC.Core.API.KPI.KpiApiImpl.1",
			"id":"ObjectScriptError",
			"params":["&lt;INVALID OREF&gt;ConstructKpiValueResponse+2^SC.Core.API.KPI.KpiApiImpl.1"
			]
		}
	],
	"summary":"ERROR #5002: ObjectScript error: &lt;INVALID OREF&gt;ConstructKpiValueResponse+2^SC.Core.API.KPI.KpiApiImpl.1"
}
REPRODUCED B3
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB353710344
EXPECTED: reject an invalid definition or return a useful client error on evaluation.
Definition accepted: ACTUAL HTTP 200
{"name":"SCOB353710344","label":"Reproduction","type":"DeepSee","baseObject":"ProductInventory","status":"Active","issueKpi":false,"deepseeKpiSpec":{"namespace":"SC","cube":"ProductInventoryCube","kpiMeasure":"NoSuchMeasure","valueType":"raw","kpiDimensions":[{"name":"product","cubeDimension":"[productCategory].[H1].[productId]"}]}}
ACTUAL HTTP 500
{
	"errors":[ {
			"code":5002,
			"domain":"%ObjectErrors",
			"error":"ERROR #5002: ObjectScript error: <INVALID OREF>ConstructKpiValueResponse+2^SC.Core.API.KPI.KpiApiImpl.1",
			"id":"ObjectScriptError",
			"params":["&lt;INVALID OREF&gt;ConstructKpiValueResponse+2^SC.Core.API.KPI.KpiApiImpl.1"
			]
		}
	],
	"summary":"ERROR #5002: ObjectScript error: &lt;INVALID OREF&gt;ConstructKpiValueResponse+2^SC.Core.API.KPI.KpiApiImpl.1"
}
REPRODUCED B3
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

A typo is stored as a valid configuration and becomes an opaque dashboard/server failure.

## Suggested fix

Validate the measure against cube metadata; check MDX execution results before dereferencing them.

## Workaround

Use a bare measure name verified in the cube metadata before saving a KPI.

## Scope and references

The input is deliberately invalid; the defect is error handling, not acceptance of invalid analytics. The local official Workbench reference already mentions SC-2643 for this family of errors. Check for an existing upstream ticket before filing; no claim of novelty.
