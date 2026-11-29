"""Idempotent installation using native SCO model and KPI APIs."""
import base64
import json
import os
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = os.environ.get("BR_SCO_BASE", "http://webgateway:80")


def api(path, payload=None, method=None):
    # Summary readers must not evaluate native KPI expressions during cube rebuilds.
    if "/kpi/values/" not in path:
        return _request(path, payload, method)
    import iris
    runtime = iris.cls("BasketReady.Install.Runtime")
    if not runtime.AcquireRead():
        raise RuntimeError("BasketReady setup or refresh is not ready")
    try:
        return _request(path, payload, method)
    finally:
        runtime.ReleaseRead()


def _request(path, payload=None, method=None):
    user, password = os.environ.get("BR_SCO_USERNAME", "SuperUser"), os.environ.get("BR_SCO_PASSWORD", "SYS")
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    req = Request(BASE + path, data=None if payload is None else json.dumps(payload).encode(),
                  headers={"Authorization": "Basic " + token, "Content-Type": "application/json"}, method=method)
    try:
        with urlopen(req, timeout=90) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"{req.get_method()} {path}: HTTP {exc.code}: {exc.read().decode()[:1500]}") from exc


def create_objects():
    import iris
    for attempt in range(30):
        try:
            api("/api/SC/scmodel/v1/objects")
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(1)
    definitions = {
        "WarehouseWeather": [("locationId", "String"), ("observedAt", "DateTime"), ("humidityPct", "Numeric"),
                             ("tempC", "Numeric"), ("source", "String")],
        "HumidityDay": [("locationId", "String"), ("day", "Date"), ("maxHumidityPct", "Numeric"),
                        ("hoursAboveThreshold", "Integer"), ("threshold", "Numeric")]
    }
    for name, fields in definitions.items():
        if iris.cls("%Dictionary.ClassDefinition")._ExistsId("SC.Data." + name):
            continue
        api("/api/SC/scmodel/v1/objects", {
            "objectName": name, "description": "BasketReady " + name,
            "attributes": [dict(name=key, dataType=kind, required=0, description=key,
                                **({"maxLength": 160} if kind == "String" else {})) for key, kind in fields]
        })
        print("Created SCO custom object " + name, flush=True)


def kpis():
    def definition(name, label, obj, cube, measure, value_type="raw", conditions=None, base=None, dimensions=None, issue=False):
        return {"name": name, "label": label, "description": label, "type": "DeepSee", "baseObject": obj,
                "status": "Active", "watchingThreshold": 90 if name == "BR_SupplierOnTime" else (70 if issue or name == "BR_CurrentHumidity" else 5),
                "warningThreshold": 80 if name == "BR_SupplierOnTime" else (85 if issue or name == "BR_CurrentHumidity" else 10),
                "issueKpi": issue, "defaultIssueSeverity": 2,
                **({"analysisService": "BasketReady.Process.HumidityAnalysis"} if issue else {}),
                "deepseeKpiSpec": {"namespace": "SC", "cube": cube, "kpiMeasure": measure, "valueType": value_type,
                                  "kpiConditions": conditions or [], "baseConditions": base or [],
                                  "kpiDimensions": [dict(name=n, label=n.title(), cubeDimension=d) for n, d in (dimensions or [])]}}
    return [
        definition("BR_SupplierOnTime", "Supplier deliveries on time (%)", "SupplyShipmentLine", "BRSupplierDelivery",
                   "%COUNT", "percentage", ["[onTime].[H1].[value].&[OnTime]"], ["[status].[H1].[value].&[Delivered]"],
                   [("supplier", "[supplier].[H1].[name]")]),
        definition("BR_ExpiringInventoryPct", "On-hand quantity expiring within 21 days (%)", "ProductInventory",
                   "BRInventory", "quantity", "percentage", ["[expiration].[H1].[status].&[Expiring]"]),
        definition("BR_LateSalesOrders", "Late sales orders", "SalesOrder", "BRSalesOrders", "%COUNT",
                   conditions=["[timeliness].[H1].[status].&[Late]"]),
        definition("BR_RevenueByProduct", "Booked sales line value by product", "SalesOrderLine", "SalesOrderLineCube", "lineValue",
                   dimensions=[("product", "[productFamily].[H1].[productName]")]),
        definition("BR_HumidityHigh", "Warehouse humidity at or above configured threshold", "HumidityDay", "BRHumidityDay", "peak",
                   conditions=["[breach].[H1].[status].&[High]"], issue=True),
        definition("BR_CurrentHumidity", "Latest warehouse humidity (%)", "WarehouseWeather", "BRWeather", "humidity",
                   conditions=["[current].[H1].[status].&[Current]"]),
    ]


def register_kpis():
    # GET per key avoids depending on the undocumented list response envelope.
    for definition in kpis():
        path = "/api/SC/scbi/v1/kpi/definitions/" + definition["name"]
        try:
            api(path)
        except RuntimeError as exc:
            if "HTTP 404" not in str(exc):
                raise
            api("/api/SC/scbi/v1/kpi/definitions", definition)
        else:
            api(path, definition, "PUT")


def build_cube(cube):
    """Retry only transient cube contention; never replay setup or data imports."""
    import iris
    for attempt in range(6):
        status = iris.cls("%DeepSee.Utils")._BuildCube(cube, 0, 0)
        if not iris.cls("%SYSTEM.Status").IsError(status):
            break
        error = str(iris.cls("%SYSTEM.Status").GetErrorText(status))
        # SCO's own minute task can briefly own a predefined cube build lock.
        if ("#20005" not in error and "Unable to obtain the lock on cube" not in error) or attempt == 5:
            raise RuntimeError(error)
        time.sleep(1)


def refresh():
    import iris
    node = iris.gref("^BasketReady")
    from .runtime import aggregate
    aggregate()
    node["cubeRevision"] = int(node["cubeRevision"] or 0) + 1
    for cube in ("BRSupplierDelivery", "BRInventory", "BRSalesOrders", "BRHumidityDay", "BRWeather", "SalesOrderLineCube"):
        build_cube(cube)
    result = api("/api/SC/scbi/v1/kpiissues", {"kpi": "BR_HumidityHigh"})
    print("BasketReady humidity evaluation: " + json.dumps(result), flush=True)
    from .packservice import refresh as refresh_pack
    packing = refresh_pack()
    # sync_issues already queues analysis for open packing blockers under packLock.
    # Only queue here when it did not, for humidity-only workloads.
    tasks = ["SC.Core.Tasks.CheckIssueAnalysisStatus"]
    if not any(b["status"] == "open" for b in packing["blockers"]):
        tasks.insert(0, "SC.Core.Tasks.AnalyzeAllNewIssues")
    for task in tasks:
        status = iris.cls(task)._New().OnTask()
        if iris.cls("%SYSTEM.Status").IsError(status):
            raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    return result


def install(app_dir):
    import iris
    status = iris.cls("BasketReady.Install.Production").Run()
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    status = iris.cls("BasketReady.Install.System").Grants()
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    from .runtime import migrate_weather
    migrate_weather()
    register_kpis()
    # Process through the same BP and DTL used by the polling service.
    status = iris.cls("BasketReady.Weather.Source").Poll()
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    status = iris.cls("BasketReady.Install.Runtime").Refresh()
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    status = iris.cls("%DeepSee.UserLibrary.Utils")._Import(str(app_dir) + "/data/extensions/warehouse-dashboard.xml", 1, 0, 0, "")
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    status = iris.cls("BasketReady.Install.System").Tasks()
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
    from .packservice import save
    from .packdata import snapshot
    from .runtime import query, today
    if not query("SELECT uid FROM BasketReady_Data.Scenario WHERE uid='initial'"):
        save('BasketReady.Data.Scenario', 'initial', payload=json.dumps(snapshot(today())))
    # Do not publish readiness until newly-created packing analyses have real workflows.
    from .runtime import query
    deadline = time.monotonic() + 180
    while True:
        status = iris.cls("BasketReady.Pack.Bridge").Pump()
        if iris.cls("%SYSTEM.Status").IsError(status):
            raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
        status = iris.cls("SC.Core.Tasks.CheckIssueAnalysisStatus")._New().OnTask()
        if iris.cls("%SYSTEM.Status").IsError(status):
            raise RuntimeError(iris.cls("%SYSTEM.Status").GetErrorText(status))
        waiting = query("SELECT uid,status FROM SC_Data.Issue WHERE processName='BasketReady.Process.BlockerAnalysis' AND status NOT IN ('workflow','closed')")
        if not waiting:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError("Packing analyses did not reach workflow: " + str(waiting))
        time.sleep(.5)
    print("BasketReady setup complete. Business date: " + str(iris.cls("BasketReady.Clock").ISO()), flush=True)
    print("Dashboard: http://127.0.0.1:52773/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard", flush=True)
