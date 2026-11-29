# DRAFT: Task reference names missing UpdateKPIssue and SingleIssueSS classes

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
bash scripts/sco-bugs/d4-task-class-names.sh
```

GET the two documented classes through Atelier, then query the installed task/service class names.

## Expected

The task reference should list the class names and queue/run flow that exist in this version.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD435523648
EXPECTED: task and service class names listed by the task reference exist.
ACTUAL HTTP 404
{"status":{"errors":[],"summary":""},"console":[],"result":{"name":"SC.Core.Tasks.UpdateKPIssue.cls","db":"","ts":"","cat":"CLS","enc":false,"content":"","status":"ERROR #16005: Document 'SC.Core.Tasks.UpdateKPIssue.cls' does NOT exist"}}
ACTUAL HTTP 404
{"status":{"errors":[],"summary":""},"console":[],"result":{"name":"SC.Core.BP.Service.SingleIssueSS.cls","db":"","ts":"","cat":"CLS","enc":false,"content":"","status":"ERROR #16005: Document 'SC.Core.BP.Service.SingleIssueSS.cls' does NOT exist"}}
CONTROL installed names: ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"Name":"SC.Core.BP.Process.RunIssueAnalysisJob"},{"Name":"SC.Core.BP.Service.QueueIssueAnalysis"},{"Name":"SC.Core.BP.Service.SingleIssueBS"},{"Name":"SC.Core.Tasks.UpdateKPIIssue"}]}}
REPRODUCED D4
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD48442445
EXPECTED: task and service class names listed by the task reference exist.
ACTUAL HTTP 404
{"status":{"errors":[],"summary":""},"console":[],"result":{"name":"SC.Core.Tasks.UpdateKPIssue.cls","db":"","ts":"","cat":"CLS","enc":false,"content":"","status":"ERROR #16005: Document 'SC.Core.Tasks.UpdateKPIssue.cls' does NOT exist"}}
ACTUAL HTTP 404
{"status":{"errors":[],"summary":""},"console":[],"result":{"name":"SC.Core.BP.Service.SingleIssueSS.cls","db":"","ts":"","cat":"CLS","enc":false,"content":"","status":"ERROR #16005: Document 'SC.Core.BP.Service.SingleIssueSS.cls' does NOT exist"}}
CONTROL installed names: ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"Name":"SC.Core.BP.Process.RunIssueAnalysisJob"},{"Name":"SC.Core.BP.Service.QueueIssueAnalysis"},{"Name":"SC.Core.BP.Service.SingleIssueBS"},{"Name":"SC.Core.Tasks.UpdateKPIIssue"}]}}
REPRODUCED D4
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

Developers cannot find or invoke the documented task and look for a nonexistent service in Visual Trace.

## Suggested fix

Use SC.Core.Tasks.UpdateKPIIssue and describe QueueIssueAnalysis / RunIssueAnalysisJob with the actual production item names.

## Workaround

Inspect the shipped production and use its existing queue/run components.

## Scope and references

Source: [Supply chain task reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_taskref). SingleIssueBS also exists as a class; existence of that class does not imply it is the configured production item.
