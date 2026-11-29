# DRAFT: BPL issue-analysis tutorial does not bind context.analysis to the framework analysis row

Status: local draft, not submitted. Classification: Documentation bug with reproducible runtime impact. Severity: Medium.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/d8-tutorial-analysis-context.sh
```

Create a valid issue and a minimal BPL following the tutorial: assign context.issueId, assign analysis fields and call saveAnalysisToIssue. Run analysis and inspect latestAnalysis. Bind context.analysis to request.issueAnalysisId, compile, and run the same issue again.

## Expected

The tutorial should preserve the assigned severity, urgency and root cause in the framework analysis returned by GET issue.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD81619786
EXPECTED: latestAnalysis contains severity 3, urgency 2, and Reproduction marker.
ACTUAL HTTP 200
{"ID":"17","recordCreatedTime":"2026-11-29T11:21:13.07Z","lastUpdatedTime":"2026-11-29T11:21:13.07Z","uid":"SCOD81619786","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOD81619786","status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:21:13.672Z","lastUpdatedTime":"2026-11-29T11:21:15.739Z","issueId":17,"runSequence":1,"processName":"SCOBug.SCOD81619786BP","status":"completed","tSessionId":18}}
CONTROL explicitly bind request.issueAnalysisId: ACTUAL HTTP 200
{"ID":"17","recordCreatedTime":"2026-11-29T11:21:13.07Z","lastUpdatedTime":"2026-11-29T11:21:45.018Z","uid":"SCOD81619786","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOD81619786","severity":3,"urgency":2,"status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:21:16.151Z","lastUpdatedTime":"2026-11-29T11:21:45.978Z","issueId":17,"runSequence":2,"processName":"SCOBug.SCOD81619786BP","severity":3,"urgency":2,"rootCauseAnalysis":"Reproduction marker","status":"completed","tSessionId":20}}
REPRODUCED D8
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD810311223
EXPECTED: latestAnalysis contains severity 3, urgency 2, and Reproduction marker.
ACTUAL HTTP 200
{"ID":"18","recordCreatedTime":"2026-11-29T11:21:46.159Z","lastUpdatedTime":"2026-11-29T11:21:46.159Z","uid":"SCOD810311223","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOD810311223","status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:21:46.695Z","lastUpdatedTime":"2026-11-29T11:22:15.606Z","issueId":18,"runSequence":1,"processName":"SCOBug.SCOD810311223BP","status":"completed","tSessionId":23}}
CONTROL explicitly bind request.issueAnalysisId: ACTUAL HTTP 200
{"ID":"18","recordCreatedTime":"2026-11-29T11:21:46.159Z","lastUpdatedTime":"2026-11-29T11:22:45.039Z","uid":"SCOD810311223","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOD810311223","severity":3,"urgency":2,"status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:22:16.054Z","lastUpdatedTime":"2026-11-29T11:22:45.219Z","issueId":18,"runSequence":2,"processName":"SCOBug.SCOD810311223BP","severity":3,"urgency":2,"rootCauseAnalysis":"Reproduction marker","status":"completed","tSessionId":25}}
REPRODUCED D8
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

The process completes successfully while the analysis results disappear. A developer can mistake this for missing business logic or a UI error.

## Suggested fix

Initialize context.analysis with SC.Core.Data.Internal.IssueAnalysis.%OpenId(request.issueAnalysisId), or change IssueContext to bind the existing framework row.

## Workaround

Use the explicit row binding shown in the successful control.

## Scope and references

Source: [BPL issue-analysis tutorial](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_bpl). The separate claim that current documentation literally uses a context= XML attribute could not be verified in the downloaded page text/code; it is not included in this draft. The script uses the valid contextsuperclass attribute in both runs.
