# DRAFT: Tutorial issue retrieval and KPI examples use incorrect API paths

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
bash scripts/sco-bugs/d5-incorrect-api-paths.sh
```

Create a valid issue. Read it through scbi/v1/issues and through scdata/v1/issues. Compare the namespace-free KPI definition URL with the SC-namespaced URL.

## Expected

Tutorial issue retrieval should use scdata and KPI examples should include the namespace segment.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD535915906
EXPECTED: documentation issue and KPI URLs resolve in namespace SC.
ACTUAL HTTP 404

ACTUAL HTTP 404
<HTML><HEAD>
<TITLE>Not Found</TITLE>
</HEAD><BODY>
<H1>Not Found</H1>
The requested URL /api/scbi/v1/kpi/definitions was not found on this server.
</BODY></HTML>

CONTROL scdata issue: ACTUAL HTTP 200
{"ID":"6","recordCreatedTime":"2026-11-29T11:15:51.489Z","lastUpdatedTime":"2026-11-29T11:15:51.489Z","uid":"SCOD535915906","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOD535915906","status":"open"}
CONTROL namespaced KPI: ACTUAL HTTP 200
{"Status":"Success","Message":"No KPI definition found"}
REPRODUCED D5
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD584831429
EXPECTED: documentation issue and KPI URLs resolve in namespace SC.
ACTUAL HTTP 404

ACTUAL HTTP 404
<HTML><HEAD>
<TITLE>Not Found</TITLE>
</HEAD><BODY>
<H1>Not Found</H1>
The requested URL /api/scbi/v1/kpi/definitions was not found on this server.
</BODY></HTML>

CONTROL scdata issue: ACTUAL HTTP 200
{"ID":"14","recordCreatedTime":"2026-11-29T11:17:51.492Z","lastUpdatedTime":"2026-11-29T11:17:51.492Z","uid":"SCOD584831429","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOD584831429","status":"open"}
CONTROL namespaced KPI: ACTUAL HTTP 200
{"Status":"Success","Message":"No KPI definition found"}
REPRODUCED D5
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

Copying the examples produces 404 responses despite a valid issue and reachable APIs.

## Suggested fix

Use /api/{NAMESPACE}/scdata/v1/issues/{uid} and /api/{NAMESPACE}/scbi/v1/kpi/... .

## Workaround

Use the working URLs demonstrated by the script.

## Scope and references

Sources: [BPL tutorial](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_bpl) and [KPI configuration example](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_kpiconfigex).
