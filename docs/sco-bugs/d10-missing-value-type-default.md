# DRAFT: KPI reference describes valueType as optional with a raw default, but omission fails

Status: local draft, not submitted. Classification: Documentation bug (new finding). Severity: Low.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/d10-missing-value-type-default.sh
```

POST a valid KPI definition without valueType. Retry with an explicit valueType raw.

## Expected

Either implement the documented default or mark valueType as required in the reference.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD1032111668
EXPECTED: omission of the documented optional valueType defaults to raw.
ACTUAL HTTP 400
{"Status":"Error","Message":"Invalid JSON input"}
CONTROL explicit raw: ACTUAL HTTP 200
{"name":"SCOD1032111668","label":"Reproduction","type":"DeepSee","baseObject":"ProductInventory","status":"Active","issueKpi":false,"deepseeKpiSpec":{"namespace":"SC","cube":"ProductInventoryCube","kpiMeasure":"totalQuantity","valueType":"raw","kpiDimensions":[{"name":"product","cubeDimension":"[productCategory].[H1].[productId]"}]}}
REPRODUCED D10
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD1081015124
EXPECTED: omission of the documented optional valueType defaults to raw.
ACTUAL HTTP 400
{"Status":"Error","Message":"Invalid JSON input"}
CONTROL explicit raw: ACTUAL HTTP 200
{"name":"SCOD1081015124","label":"Reproduction","type":"DeepSee","baseObject":"ProductInventory","status":"Active","issueKpi":false,"deepseeKpiSpec":{"namespace":"SC","cube":"ProductInventoryCube","kpiMeasure":"totalQuantity","valueType":"raw","kpiDimensions":[{"name":"product","cubeDimension":"[productCategory].[H1].[productId]"}]}}
REPRODUCED D10
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

A client following the attribute table receives Invalid JSON input instead of a raw KPI.

## Suggested fix

Apply raw before validation or correct the required/default documentation.

## Workaround

Always specify valueType explicitly.

## Scope and references

Source: [KPI API reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_kpi). The control differs only by the omitted property, isolating it from other required fields.
