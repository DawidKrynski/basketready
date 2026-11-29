# DRAFT: KPI measure documentation suggests MDX notation that fails at runtime

Status: local draft, not submitted. Classification: Documentation bug; overlaps B3. Severity: Low.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/d2-mdx-measure-documentation.sh
```

Build minimal ProductInventoryCube data. Define a raw KPI with kpiMeasure [Measures].[totalQuantity] and read its value. Replace only the measure with totalQuantity and repeat.

## Expected

The reference should explicitly require a bare measure name and show the correct notation.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD23263116
EXPECTED: the documented MDX measure reference is accepted or clearly rejected.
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
CONTROL bare measure works: ACTUAL HTTP 200
{"kpiName":"SCOD23263116","values":[{"label":"kpi","value":3}]}
REPRODUCED D2
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD281521488
EXPECTED: the documented MDX measure reference is accepted or clearly rejected.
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
CONTROL bare measure works: ACTUAL HTTP 200
{"kpiName":"SCOD281521488","values":[{"label":"kpi","value":3}]}
REPRODUCED D2
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

A natural interpretation of the documented MDX-format instruction produces a stored KPI that fails at runtime.

## Suggested fix

Clarify the accepted measure syntax and validate it in the API.

## Workaround

Use totalQuantity, lineValue or %COUNT without a [Measures] prefix.

## Scope and references

Source: [KPI API reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_kpi). Treat this as a documentation correction accompanying B3, not a second independent product bug for bonus purposes.
