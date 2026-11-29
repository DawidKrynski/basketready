# DRAFT: Missing analysis process triggers UNDEFINED inside RunIssueAnalysisJob.OnError

Status: local draft, not submitted. Classification: Product bug. Severity: Low.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/b8-analysis-error-handler.sh
```

Create a valid issue, request analysis with a unique nonexistent process name, and wait for status failed. Query the production error log for that unique process name.

## Expected

Report the missing process once through normal failure handling, without a second exception in OnError.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB815930774
CONTROL expected missing-process failure: ACTUAL HTTP 200
{"ID":"3","recordCreatedTime":"2026-11-29T11:15:15.899Z","lastUpdatedTime":"2026-11-29T11:15:15.899Z","uid":"SCOB815930774","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOB815930774","status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:15:15.983Z","lastUpdatedTime":"2026-11-29T11:15:44.887Z","issueId":3,"runSequence":1,"processName":"SCOB815930774Missing","status":"failed","statusMessage":"Business Process SCOB815930774Missing does not exist in production"}}
EXPECTED: the missing process is reported without an exception inside OnError.
ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"Text":"ERROR <Ens>ErrBPTerminated: Terminating BP Run Issue Analysis # due to error: ERROR #5001: Business Process SCOB815930774Missing does not exist in production\r\n+\r\nERROR <Ens>ErrException: <UNDEFINED>OnError+23^SC.Core.BP.Process.RunIssueAnalysisJob.1 *issueAnalysisObj -- logged as '-' number - @''\r\n  > ERROR #5001: Business Process SCOB815930774Missing does not exist in production\r\n  > ERROR <Ens>ErrException: <UNDEFINED>OnError+23^SC.Core.BP.Process.RunIssueAnalysisJob.1 *issueAnalysisObj -- logged as '-' number - @''"}]}}
REPRODUCED B8
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB864627410
CONTROL expected missing-process failure: ACTUAL HTTP 200
{"ID":"11","recordCreatedTime":"2026-11-29T11:17:15.22Z","lastUpdatedTime":"2026-11-29T11:17:15.22Z","uid":"SCOB864627410","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOB864627410","status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:17:15.299Z","lastUpdatedTime":"2026-11-29T11:17:44.982Z","issueId":11,"runSequence":1,"processName":"SCOB864627410Missing","status":"failed","statusMessage":"Business Process SCOB864627410Missing does not exist in production"}}
EXPECTED: the missing process is reported without an exception inside OnError.
ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"Text":"ERROR <Ens>ErrBPTerminated: Terminating BP Run Issue Analysis # due to error: ERROR #5001: Business Process SCOB864627410Missing does not exist in production\r\n+\r\nERROR <Ens>ErrException: <UNDEFINED>OnError+23^SC.Core.BP.Process.RunIssueAnalysisJob.1 *issueAnalysisObj -- logged as '-' number - @''\r\n  > ERROR #5001: Business Process SCOB864627410Missing does not exist in production\r\n  > ERROR <Ens>ErrException: <UNDEFINED>OnError+23^SC.Core.BP.Process.RunIssueAnalysisJob.1 *issueAnalysisObj -- logged as '-' number - @''"}]}}
REPRODUCED B8
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

The secondary exception obscures the actual configuration error and adds avoidable error entries to production monitoring.

## Suggested fix

Initialize issueAnalysisObj before any branch can reference it, and guard object access in OnError.

## Workaround

Validate the target production item before requesting analysis.

## Scope and references

The REST analysis request itself returns 201; the failure is asynchronous. The evidence includes the HTTP 200 query response containing the exact production log error, not an invented HTTP 500 from runissueanalysis.
