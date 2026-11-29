# DRAFT: KPI reference lists resolutionService instead of analysisService

Status: local draft, not submitted. Classification: Documentation bug. Severity: Low.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/d3-resolution-service-field.sh
```

Create a valid KPI definition with resolutionService. Retry with the same value under analysisService.

## Expected

The attribute table should name analysisService, the field accepted by the deployed API.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD335031422
EXPECTED: resolutionService from the KPI reference is accepted.
ACTUAL HTTP 400
{"Status":"Error","Message":"Invalid JSON input"}
CONTROL analysisService accepted: ACTUAL HTTP 200
{"name":"SCOD335031422","label":"Reproduction","type":"DeepSee","baseObject":"ProductInventory","status":"Active","issueKpi":false,"analysisService":"ReproductionProcess","deepseeKpiSpec":{"namespace":"SC","cube":"ProductInventoryCube","kpiMeasure":"totalQuantity","valueType":"raw","kpiDimensions":[{"name":"product","cubeDimension":"[productCategory].[H1].[productId]"}]}}
REPRODUCED D3
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD383925470
EXPECTED: resolutionService from the KPI reference is accepted.
ACTUAL HTTP 400
{"Status":"Error","Message":"Invalid JSON input"}
CONTROL analysisService accepted: ACTUAL HTTP 200
{"name":"SCOD383925470","label":"Reproduction","type":"DeepSee","baseObject":"ProductInventory","status":"Active","issueKpi":false,"analysisService":"ReproductionProcess","deepseeKpiSpec":{"namespace":"SC","cube":"ProductInventoryCube","kpiMeasure":"totalQuantity","valueType":"raw","kpiDimensions":[{"name":"product","cubeDimension":"[productCategory].[H1].[productId]"}]}}
REPRODUCED D3
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

Following the reference prevents KPI creation and hides the issue-analysis configuration option.

## Suggested fix

Rename the documented field and explain that it identifies the production analysis item.

## Workaround

Use analysisService.

## Scope and references

Source: [KPI API reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_kpi). The control has issueKpi false, so the test does not enqueue a real analysis.
