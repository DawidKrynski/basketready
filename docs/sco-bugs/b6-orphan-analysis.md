# DRAFT: Deleting an issue leaves its IssueAnalysis record pointing to a missing issue

Status: local draft, not submitted. Classification: Product bug (narrow lifecycle inconsistency). Severity: Low to medium.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/b6-orphan-analysis.sh
```

Create a location and issue. Request analysis by a nonexistent process and wait for the native failed result. Record the numeric issue ID. DELETE the issue, verify GET returns 404, then query IssueAnalysis for that numeric ID.

## Expected

Delete associated analysis data, or expose and document an intentional independent retention policy with a usable parent reference.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB69720438
CONTROL failed analysis is linked to the issue: ACTUAL HTTP 200
{"ID":"1","recordCreatedTime":"2026-11-29T11:14:57.924Z","lastUpdatedTime":"2026-11-29T11:14:57.924Z","uid":"SCOB69720438","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOB69720438","status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:14:58.173Z","lastUpdatedTime":"2026-11-29T11:15:14.917Z","issueId":1,"runSequence":1,"processName":"SCOB69720438Missing","status":"failed","statusMessage":"Business Process SCOB69720438Missing does not exist in production"}}
ACTUAL HTTP 200
{"Status":"Success","Message":"Successfully deleted Issue with uid [SCOB69720438]. "}
EXPECTED: delete associated analyses or document an accessible retention policy.
ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"issueId":1,"status":"failed"}]}}
REPRODUCED B6
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB656227163
CONTROL failed analysis is linked to the issue: ACTUAL HTTP 200
{"ID":"9","recordCreatedTime":"2026-11-29T11:16:46.384Z","lastUpdatedTime":"2026-11-29T11:16:46.384Z","uid":"SCOB656227163","description":"Reproduction issue","triggerType":"API","impactedObjectType":"Location","impactedObjectId":"SCOB656227163","status":"open","latestAnalysis":{"recordCreatedTime":"2026-11-29T11:16:46.462Z","lastUpdatedTime":"2026-11-29T11:17:14.974Z","issueId":9,"runSequence":1,"processName":"SCOB656227163Missing","status":"failed","statusMessage":"Business Process SCOB656227163Missing does not exist in production"}}
ACTUAL HTTP 200
{"Status":"Success","Message":"Successfully deleted Issue with uid [SCOB656227163]. "}
EXPECTED: delete associated analyses or document an accessible retention policy.
ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"issueId":9,"status":"failed"}]}}
REPRODUCED B6
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

Repeated creation/deletion accumulates analysis rows whose parent issue can no longer be retrieved through the issue API.

## Suggested fix

Add explicit lifecycle handling for analyses and their scenarios when deleting an issue, or document retention and provide supported retrieval/purge operations.

## Workaround

Prefer closing issues. Administrators can remove proven test-only orphan analyses after checking their IDs and retention requirements.

## Scope and references

The standalone reproducer deliberately uses a failed analysis, avoiding a custom workflow as a prerequisite. It proves analysis orphaning only. An additional local workflow probe left one analysis and one ActionScenario after issue deletion; workflow message retention alone is not treated as a product defect. Confirm intended retention with maintainers before prioritizing this report.
