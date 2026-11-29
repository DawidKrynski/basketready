# DRAFT: Issue creation with missing impact fields returns a misleading empty-object 404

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
bash scripts/sco-bugs/b5-missing-impact-fields.sh
```

POST an issue with a unique uid and description, omitting impactedObjectType and impactedObjectId. Check that no issue was created.

## Expected

Return HTTP 400 identifying the required impact fields.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB5941855
EXPECTED HTTP 400 identifying missing impactedObjectType / impactedObjectId.
ACTUAL HTTP 404
{"Status":"Error","Message":"Unable to find  with uid []"}
REPRODUCED B5
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB555912390
EXPECTED HTTP 400 identifying missing impactedObjectType / impactedObjectId.
ACTUAL HTTP 404
{"Status":"Error","Message":"Unable to find  with uid []"}
REPRODUCED B5
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

An integration developer receives an object-not-found error without either the object type or identifier, making an invalid request harder to diagnose.

## Suggested fix

Validate required impact fields before attempting the referenced-object lookup.

## Workaround

Always provide an existing impactedObjectType and impactedObjectId.

## Scope and references

The duplicate-UID subclaim from the candidate list was not reproduced: a complete duplicate request returns HTTP 400 with an explicit UID-already-exists message. This draft covers missing fields only.
