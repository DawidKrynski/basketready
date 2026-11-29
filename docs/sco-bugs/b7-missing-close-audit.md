# DRAFT: Manual issue closure does not populate closeTime or resolutionUser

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
bash scripts/sco-bugs/b7-missing-close-audit.sh
```

Create a location and a valid issue through scdata. Close it with closeissue and a comment, then GET the issue.

## Expected

Persist a closure timestamp and the authenticated resolving user alongside the closed status.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB715025671
EXPECTED: closing an issue records closeTime and resolutionUser.
ACTUAL HTTP 200
{"Status":"Success","Message":"Successfully closed issue with id [SCOB715025671]. "}
ACTUAL HTTP 200
{"ID":"2","recordCreatedTime":"2026-11-29T11:15:15.841Z","lastUpdatedTime":"2026-11-29T11:15:15.851Z","uid":"SCOB715025671","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOB715025671","status":"closed","resolutionType":"manual","resolutionNote":"Reproduction close"}
REPRODUCED B7
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB76371957
EXPECTED: closing an issue records closeTime and resolutionUser.
ACTUAL HTTP 200
{"Status":"Success","Message":"Successfully closed issue with id [SCOB76371957]. "}
ACTUAL HTTP 200
{"ID":"10","recordCreatedTime":"2026-11-29T11:17:15.163Z","lastUpdatedTime":"2026-11-29T11:17:15.172Z","uid":"SCOB76371957","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOB76371957","status":"closed","resolutionType":"manual","resolutionNote":"Reproduction close"}
REPRODUCED B7
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

The issue has a closed status but lacks an audit timestamp and resolver. Consumers of the IssueCube duration measure cannot reliably calculate completed issue lifetimes from these records.

## Suggested fix

Set closeTime and resolutionUser in the shared closure path, including workflow and automatic closure paths as appropriate.

## Workaround

Capture the closure timestamp and authenticated user in the calling application; if permitted, PATCH the corresponding fields explicitly.

## Scope and references

The standalone reproducer isolates manual closure. A separate native workflow probe selected option A, reached status closed and resolutionType bpl, and also omitted both fields. No claim is made about every possible automatic closure path.
