# DRAFT: Analytics overview lists purchase-order cubes absent from the CE image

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
bash scripts/sco-bugs/d6-documented-cube-inventory.sh
```

List shipped cube definitions through the dictionary and the DeepSee cube inventory endpoint on the clean image.

## Expected

The versioned overview should accurately identify the cubes bundled in the CE image, or state edition/installation prerequisites.

## Actual and repeatability

Both independent runs reproduced the observation and completed fixture cleanup. The transcripts below preserve the exact HTTP statuses and bodies; runtime IDs and timestamps are intentionally retained. HTTP transport CRLF is rendered as normal Markdown line breaks. `CONTROL` labels identify successful comparisons. SQL/dictionary queries use Atelier and are not presented as native SCO mutation responses.

<details>
<summary>Run 1: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD637018499
EXPECTED: the documented PurchaseOrder and PurchaseOrderLine cubes are installed.
ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"Name":"SC.Core.Analytics.Cube.ConsolidatedInventoryCube"},{"Name":"SC.Core.Analytics.Cube.IssueCube"},{"Name":"SC.Core.Analytics.Cube.PredictedInventoryCube"},{"Name":"SC.Core.Analytics.Cube.ProductInventoryCube"},{"Name":"SC.Core.Analytics.Cube.SalesOrderCube"},{"Name":"SC.Core.Analytics.Cube.SalesOrderLineCube"},{"Name":"SC.Core.Analytics.Cube.SalesShipmentCube"},{"Name":"SC.Core.Analytics.Cube.SupplyShipmentCube"}]}}
CONTROL REST cube inventory: ACTUAL HTTP 200
{"Info":{"Error":"","Type":"all","BaseCube":""},"Result":{"Cubes":[{"name":"ConsolidatedInventoryCube","displayName":"ConsolidatedInventoryCube","lastModified":"2026-10-01 13:41:06","type":"cube"},{"name":"IssueCube","displayName":"IssueCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"PredictedInventoryCube","displayName":"PredictedInventoryCube","lastModified":"2026-10-01 13:41:06","type":"cube"},{"name":"ProductInventoryCube","displayName":"ProductInventoryCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"SalesOrderCube","displayName":"SalesOrderCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"SalesOrderLineCube","displayName":"SalesOrderLineCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"SalesShipmentCube","displayName":"SalesShipmentCube","lastModified":"2026-10-01 13:41:13","type":"cube"},{"name":"SupplyShipmentCube","displayName":"SupplyShipmentCube","lastModified":"2026-10-01 13:41:13","type":"cube"}]}}
REPRODUCED D6
CLEANUP OK (owned fixtures removed)
```

</details>

<details>
<summary>Run 2: exact status and response bodies (exit 0)</summary>

```text
RUN SCOD68599860
EXPECTED: the documented PurchaseOrder and PurchaseOrderLine cubes are installed.
ACTUAL HTTP 200
{"status":{"errors":[],"summary":""},"console":[],"result":{"content":[{"Name":"SC.Core.Analytics.Cube.ConsolidatedInventoryCube"},{"Name":"SC.Core.Analytics.Cube.IssueCube"},{"Name":"SC.Core.Analytics.Cube.PredictedInventoryCube"},{"Name":"SC.Core.Analytics.Cube.ProductInventoryCube"},{"Name":"SC.Core.Analytics.Cube.SalesOrderCube"},{"Name":"SC.Core.Analytics.Cube.SalesOrderLineCube"},{"Name":"SC.Core.Analytics.Cube.SalesShipmentCube"},{"Name":"SC.Core.Analytics.Cube.SupplyShipmentCube"}]}}
CONTROL REST cube inventory: ACTUAL HTTP 200
{"Info":{"Error":"","Type":"all","BaseCube":""},"Result":{"Cubes":[{"name":"ConsolidatedInventoryCube","displayName":"ConsolidatedInventoryCube","lastModified":"2026-10-01 13:41:06","type":"cube"},{"name":"IssueCube","displayName":"IssueCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"PredictedInventoryCube","displayName":"PredictedInventoryCube","lastModified":"2026-10-01 13:41:06","type":"cube"},{"name":"ProductInventoryCube","displayName":"ProductInventoryCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"SalesOrderCube","displayName":"SalesOrderCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"SalesOrderLineCube","displayName":"SalesOrderLineCube","lastModified":"2026-10-01 13:41:12","type":"cube"},{"name":"SalesShipmentCube","displayName":"SalesShipmentCube","lastModified":"2026-10-01 13:41:13","type":"cube"},{"name":"SupplyShipmentCube","displayName":"SupplyShipmentCube","lastModified":"2026-10-01 13:41:13","type":"cube"}]}}
REPRODUCED D6
CLEANUP OK (owned fixtures removed)
```

</details>

## User impact

A developer plans a purchase-order KPI against a cube that is not present.

## Suggested fix

Correct the bundled cube list or explain how the missing cubes are installed.

## Workaround

Define a purchase-order cube explicitly, or use an applicable shipped shipment cube.

## Scope and references

Source: [Analytics cubes overview](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_cubes). The confirmed mismatch is PurchaseOrder/PurchaseOrderLine. The generic wording Inventory is not by itself treated as proof that an exact InventoryCube class should exist; ProductInventoryCube is present.
