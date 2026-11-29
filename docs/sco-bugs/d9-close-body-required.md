# DRAFT: Close-issue example omits the required JSON body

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
bash scripts/sco-bugs/d9-close-body-required.sh
```

Create a valid issue. POST closeissue with no request body, then repeat with an empty JSON object.

## Expected

The guide should show the required JSON body and document the optional comment field.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD950229518
EXPECTED: the close-issue documentation states that a JSON body is required.
ACTUAL HTTP 400
{
	"errors":[ {
			"code":8727,
			"domain":"%ObjectErrors",
			"error":"ERROR #8727: Parameter required: body.",
			"id":"RESTRequired",
			"params":["body"
			]
		}
	],
	"summary":"ERROR #8727: Parameter required: body."
}
CONTROL empty JSON object: ACTUAL HTTP 200
{"Status":"Success","Message":"Successfully closed issue with id [SCOD950229518]. "}
REPRODUCED D9
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD999120143
EXPECTED: the close-issue documentation states that a JSON body is required.
ACTUAL HTTP 400
{
	"errors":[ {
			"code":8727,
			"domain":"%ObjectErrors",
			"error":"ERROR #8727: Parameter required: body.",
			"id":"RESTRequired",
			"params":["body"
			]
		}
	],
	"summary":"ERROR #8727: Parameter required: body."
}
CONTROL empty JSON object: ACTUAL HTTP 200
{"Status":"Success","Message":"Successfully closed issue with id [SCOD999120143]. "}
REPRODUCED D9
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

The documented request fails with a missing-body error instead of closing the issue.

## Suggested fix

Add a JSON body example, such as {"comment":"Resolved"}, to the close-issue section.

## Workaround

Send {} or an object containing comment.

## Scope and references

Source: [Issue analysis API guide](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_issue). Requiring a body is not itself treated as a product bug; the defect is the incomplete guide.
