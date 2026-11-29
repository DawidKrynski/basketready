# DRAFT: Custom-model request missing required attribute metadata returns HTTP 500

Status: local draft, not submitted. Classification: Product bug (new finding). Severity: Low.

## Environment

- Product: InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
- IRIS: 2026.1.0.234.1com, Linux x86_64.
- Image: `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`.
- RepoDigest from `docker image inspect`: `sha256:b3f81d4a530251b9ed937125599b5f9c1fbde8f9b965b1a9f2098ec1febf6197`.
- Verified on 2026-11-29, namespace SC, official SCO/webgateway services, without BasketReady or CrunchCo data.

## Reproduce

Use a disposable plain instance with working authenticated scdata, scbi, scmodel and Atelier APIs. Set `SCO_BASE_URL`, `SCO_USERNAME` and `SCO_PASSWORD` to that instance's existing credentials. The script is standalone and requires only Bash 4+ and curl on the client. It creates its own fixtures and removes them on exit.

```bash
bash scripts/sco-bugs/b13-model-validation-status.sh
```

POST a custom-object definition whose numeric attribute has a name, type and description but omits required. Verify no class was created.

## Expected

Return HTTP 400 for invalid client input, preserving the useful validation message.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB136916036
EXPECTED HTTP 400 for an attribute missing required metadata.
ACTUAL HTTP 500
{"Status":"Error","Message":"Invalid attribute definition found for custom object [SCOB136916036]: property [required] must be defined."}
REPRODUCED B13
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOB1353411646
EXPECTED HTTP 400 for an attribute missing required metadata.
ACTUAL HTTP 500
{"Status":"Error","Message":"Invalid attribute definition found for custom object [SCOB1353411646]: property [required] must be defined."}
REPRODUCED B13
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

Clients and monitoring systems classify a correctable payload mistake as a server failure and may retry it unnecessarily.

## Suggested fix

Map model-validation failures to a client-error status before class generation.

## Workaround

Provide required as 0 or 1 on every attribute.

## Scope and references

The report concerns status classification, not the requirement to supply metadata. No custom object is created by the observed failed request.
