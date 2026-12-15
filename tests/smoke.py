"""Runtime acceptance against a running local SCO stack. No third-party dependencies."""
import base64
from collections import Counter
from datetime import date, datetime, timedelta
import json
import math
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = os.environ.get("BR_BASE_URL", "http://127.0.0.1:52773")
USER = os.environ.get("BR_SCO_USERNAME", "SuperUser")
PASSWORD = os.environ.get("BR_SCO_PASSWORD", "SYS")
AUTH = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
ROOT = Path(__file__).resolve().parents[1]


def call(path, body=None, expected=200, auth=True, raw=False):
    request_auth = AUTH
    if os.environ.get("BR_TEST_OPERATOR") == "1" and (
            path.startswith("/api/basketready/") or "/completeissueworkflow/" in path):
        request_auth = "Basic " + base64.b64encode(b"sam:BasketReadyDemo1!").decode()
    request = Request(BASE + path, data=None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type": "application/json", **({"Authorization": request_auth} if auth else {})})
    try:
        with urlopen(request, timeout=120) as response:
            status, text = response.status, response.read().decode()
    except HTTPError as exc:
        status, text = exc.code, exc.read().decode()
    assert status == expected, (path, status, text[:1500])
    return text if raw else json.loads(text)


def sql(query, namespace="SC"):
    data = call(f"/api/atelier/v1/{namespace}/action/query", {"query": query})
    assert not data.get("status", {}).get("errors"), data
    assert not data.get("result", {}).get("sqlcode", 0), data
    return data["result"]["content"]


def scalar(query, namespace="SC"):
    return next(iter(sql(query, namespace)[0].values()))


def run_os(source):
    command = ["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"]
    result = subprocess.run(command, input=source + "\nhalt\n", text=True, capture_output=True, cwd=ROOT, timeout=240)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "SMOKE_OK=1" in result.stdout, result.stdout + result.stderr
    return result.stdout


def values(name, dimension=None):
    return call("/api/SC/scbi/v1/kpi/values/" + name + ("?expandDimension=" + dimension if dimension else ""))["values"]


def counts():
    tables = ("WarehouseWeather", "HumidityDay", "Issue")
    result = {name: scalar(f"SELECT COUNT(*) FROM SC_Data.{name}" + (" WHERE triggerObjectId='BR_HumidityHigh'" if name == "Issue" else "")) for name in tables}
    result["kpis"] = scalar("SELECT COUNT(*) FROM SC_Core_Analytics_KPI.KpiDefinition WHERE name %STARTSWITH 'BR_'")
    result["items"] = scalar("SELECT COUNT(*) FROM Ens_Config.Item WHERE Name %STARTSWITH 'BasketReady'")
    result["task"] = scalar("SELECT COUNT(*) FROM %SYS.Task WHERE Name='BasketReady Refresh'", "%25SYS")
    result["membership"] = scalar("SELECT COUNT(*) FROM EnsLib_Workflow.RoleMembership")
    return result


def issues():
    rows = call("/api/SC/scdata/v1/issues?triggerObjectId=BR_HumidityHigh&pageSize=100")
    return [call("/api/SC/scdata/v1/issues/" + row["uid"]) for row in rows]


def reference_lots(source, item, as_of, min_days=21, location=None):
    """Independent FEFO oracle over raw native rows, without planner imports."""
    stamp = date.fromisoformat(as_of)
    zones = {r['lotUid']: r['zone'] for r in source['zones']}
    classifications = {r['productId']: bool(int(r['humiditySensitive']))
                       for r in source['components'] if r['humiditySensitive'] not in (None, '')}
    removed = {}
    for row in source['dispositions']:
        removed[row['lotUid']] = removed.get(row['lotUid'], 0) + float(row['quantity'])
    released = {p['lotUid'] for p in source['policies'] if p['kind'] == 'release'}
    exposed_locations = set()
    for row in source['humidity']:
        observed_day = (date(1840, 12, 31) + timedelta(days=int(row['day']))
                        if str(row['day']).isdigit() else date.fromisoformat(str(row['day'])[:10]))
        if observed_day <= stamp and float(row['maxHumidityPct']) >= float(row['threshold']):
            exposed_locations.add(row['locationId'])
    result = []
    for row in source['lots']:
        if row['productId'] != item or (location and row['siteLocationId'] != location):
            continue
        available = max(0, float(row['quantity'] or 0) - float(row['quantityReserved'] or 0)
                        - removed.get(row['uid'], 0))
        expires = datetime.fromisoformat(str(row['expirationDate'])) if row['expirationDate'] else None
        days_left = (expires.date() - stamp).days if expires else None
        held = (classifications.get(item, True) and zones.get(row['uid'], 'ambient') != 'dry room'
                and row['siteLocationId'] in exposed_locations and row['uid'] not in released)
        reason = ('no available quantity' if available <= 0 else
                  'unknown expiration date' if expires is None else
                  'expired' if days_left < 0 else
                  f'expires within {min_days} days' if days_left <= min_days else
                  'humidity hold' if held else None)
        result.append(dict(uid=row['uid'], available=available, eligible=reason is None,
                           reason=reason, expirationOrder=expires or datetime.max))
    return sorted(result, key=lambda row: (row['expirationOrder'], row['uid']))


# Wait for the whole setup, not merely the IRIS listener.
deadline = time.monotonic() + 240
while True:
    try:
        summary = call("/api/basketready/v1/summary")
        assert len(summary["kpis"]) == 6
        break
    except Exception:
        if time.monotonic() >= deadline:
            raise
        time.sleep(2)

assert summary["asOf"] == "2026-12-14", summary["asOf"]
call("/api/basketready/v1/lots?item=PART004", expected=401, auth=False, raw=True)
definitions = call("/api/SC/scbi/v1/kpi/definitions")
assert len({k["name"] for k in definitions if k["name"].startswith("BR_")}) == 6

# Independent SQL comparison of all supplier numerators and denominators.
supplier_sql = """
 SELECT u.name AS supplier, COUNT(*) AS delivered,
 SUM(CASE WHEN CAST(s.actualTimeOfArrival AS DATE) <= CAST(
 COALESCE(l.requestedDeliveryDate,p.requestedDeliveryDate,s.requestedTimeOfArrival) AS DATE) THEN 1 ELSE 0 END) AS onTime
 FROM SC_Data.SupplyShipmentLine x
 JOIN SC_Data.SupplyShipment s ON x.supplyShipmentId=s.uid
 JOIN SC_Data.Supplier u ON u.uid=s.supplierId
 LEFT JOIN SC_Data.PurchaseOrderLine l ON l.uid=x.purchaseOrderLineId
 LEFT JOIN SC_Data.PurchaseOrder p ON p.uid=x.purchaseOrderId
 WHERE s.actualTimeOfArrival IS NOT NULL GROUP BY u.name ORDER BY u.name
"""
supplier_rows = sql(supplier_sql)
actual = {row["label"].casefold(): row for row in values("BR_SupplierOnTime", "supplier")}
assert len(actual) == len(supplier_rows) == 6, actual
for row in supplier_rows:
    found = actual[row["supplier"].casefold()]
    assert found["details"]["rawValue"] == row["onTime"], (row, found)
    assert found["details"]["baseValue"] == row["delivered"], (row, found)
    # SCO rounds percentage values up, while details retain exact counts.
    assert found["value"] == math.ceil(100 * row["onTime"] / row["delivered"]), (row, found)
    print(f"Supplier {row['supplier']}: {row['onTime']}/{row['delivered']} = {100*row['onTime']/row['delivered']:.4f}% (SCO {found['value']}%)")

average = scalar("""
 SELECT AVG(DATEDIFF('dd',CAST(COALESCE(l.requestedDeliveryDate,p.requestedDeliveryDate,s.requestedTimeOfArrival) AS DATE),CAST(s.actualTimeOfArrival AS DATE)))
 FROM SC_Data.SupplyShipmentLine x JOIN SC_Data.SupplyShipment s ON s.uid=x.supplyShipmentId
 LEFT JOIN SC_Data.PurchaseOrderLine l ON l.uid=x.purchaseOrderLineId
 LEFT JOIN SC_Data.PurchaseOrder p ON p.uid=x.purchaseOrderId
 WHERE CAST(s.actualTimeOfArrival AS DATE)>CAST(COALESCE(l.requestedDeliveryDate,p.requestedDeliveryDate,s.requestedTimeOfArrival) AS DATE)
""")
average_cube = call("/api/deepsee/v3/SC/Data/MDXExecute", {"MDX": "SELECT [Measures].[averageDaysLate] ON 0 FROM [BRSupplierDelivery]"})
assert abs(average_cube["Result"]["CellData"][0]["ValueLogical"] - average) < 0.000001

# FEFO, availability, day 21 boundary, optional filters, error JSON.
inventory_source = dict(
    lots=sql('SELECT uid,productId,siteLocationId,quantity,quantityReserved,expirationDate FROM SC_Data.ProductInventory'),
    zones=sql('SELECT lotUid,zone FROM SC_Data.PackLotZone'),
    components=sql('SELECT productId,humiditySensitive FROM SC_Data.PackComponent'),
    dispositions=sql('SELECT lotUid,quantity FROM SC_Data.PackDisposition'),
    humidity=sql('SELECT locationId,day,maxHumidityPct,threshold FROM SC_Data.HumidityDay'),
    policies=[json.loads(r['payload']) for r in sql('SELECT payload FROM BasketReady_Data.Policy')])
for item in ("PART004", "PART005", "PART006"):
    listing = call("/api/basketready/v1/lots?" + urlencode({"item": item}))
    assert listing["lots"], listing
    entries = listing["lots"]
    eligible = [row for row in entries if row["eligible"]]
    assert eligible, (item, entries)
    selected = call("/api/basketready/v1/lots/next?" + urlencode({"item": item}))
    assert selected["lot"]["uid"] == eligible[0]["uid"]
    assert selected["lot"]["daysLeft"] > 21 and selected["lot"]["available"] > 0
    direct = reference_lots(inventory_source, item, summary['asOf'])
    assert [r['uid'] for r in direct] == [r['uid'] for r in entries]
    for expected, entry in zip(direct, entries):
        assert expected['eligible'] == entry['eligible'] and expected['reason'] == entry['reason'], (expected, entry)
        assert math.isclose(expected['available'], entry.get('expectedAvailable', entry['available']), abs_tol=1e-6), (expected, entry)
    first = next(r for r in direct if r['eligible'])
    assert first['uid'] == selected['lot']['uid'], (first, selected)
    assert math.isclose(first['available'], selected['lot'].get('expectedAvailable', selected['lot']['available']), abs_tol=1e-6)
    filtered = call("/api/basketready/v1/lots/next?" + urlencode({"item": item, "asOf": "2026-12-14", "minDays": 21, "location": "LOC-WARE-001"}))
    local = next(r for r in reference_lots(inventory_source, item, '2026-12-14', location='LOC-WARE-001') if r['eligible'])
    assert filtered['lot']['uid'] == local['uid']
    assert math.isclose(local['available'], filtered['lot'].get('expectedAvailable', filtered['lot']['available']), abs_tol=1e-6)
    print(f"Next lot {item}: {selected['lot']['uid']} expires {selected['lot']['expirationDate']}, available {selected['lot']['available']}")
for suffix in ("", "?item=unknown", "?item=PART004&asOf=bad", "?item=PART004&asOf=2026-12-11oops",
               "?item=PART004&asOf=20261211", "?item=PART004&asOf=2026-W50-5",
               "?item=PART004&minDays=-1", "?item=PART004&minDays=x", "?item=PART004&location=unknown"):
    assert call("/api/basketready/v1/lots/next" + suffix, expected=400)["message"]
assert call("/api/basketready/v1/lots/next?item=PART004&asOf=2099-01-01", expected=404)["lot"] is None
assert call("/api/basketready/v1/lots/next?item=PART004&location=LOC-CUST-1", expected=404)["message"]

snapshot_stock = sql("""SELECT SUM(quantity) AS total,
 SUM(CASE WHEN CAST(expirationDate AS DATE)<=TO_DATE('2027-01-01','YYYY-MM-DD') THEN quantity ELSE 0 END) AS expiring,
 SUM(CASE WHEN CAST(expirationDate AS DATE)<TO_DATE('2026-12-11','YYYY-MM-DD') THEN quantity ELSE 0 END) AS expired
 FROM SC_Data.ProductInventory""")[0]
assert snapshot_stock == {'total':122783, 'expiring':69660, 'expired':5091}, snapshot_stock
open_po = sql("""SELECT SUM(l.quantity) AS units,SUM(l.value) AS value FROM SC_Data.PurchaseOrderLine l
 JOIN SC_Data.PurchaseOrder p ON p.uid=l.purchaseOrderId WHERE p.orderStatus='Open'
 AND (l.status IS NULL OR l.status NOT IN ('Closed','Cancelled'))""")[0]
print('Snapshot SQL stock: ' + json.dumps(snapshot_stock) + '; open PO: ' + json.dumps(open_po))
assert open_po == {'units':81190, 'value':465955}, open_po
for suffix, status in [('summary?asOf=bad',400),('summary?asOf=2099-01-01',400),('missing/path',404)]:
    error = call('/api/basketready/v1/'+suffix, expected=status)
    assert error['error'] and error['message']

# All remaining KPI values, independently checked where source data exists.
expiring = values("BR_ExpiringInventoryPct")[0]
inventory = sql("""SELECT SUM(CASE WHEN quantity>0 THEN quantity ELSE 0 END) AS total,
                  SUM(CASE WHEN quantity>0 AND CAST(expirationDate AS DATE)<=TO_DATE('2027-01-04','YYYY-MM-DD')
                  THEN quantity ELSE 0 END) AS expiring FROM SC_Data.ProductInventory""")[0]
assert expiring["details"]["rawValue"] == inventory["expiring"]
assert expiring["details"]["baseValue"] == inventory["total"]
late = values("BR_LateSalesOrders")[0]["value"]
late_sql = scalar("""SELECT COUNT(*) FROM SC_Data.SalesOrder o WHERE
 (o.orderStatus='Open' AND CAST(COALESCE(o.committedShipDate,o.requestedShipDate) AS DATE)<TO_DATE('2026-12-14','YYYY-MM-DD'))
 OR EXISTS (SELECT 1 FROM SC_Data.SalesShipmentLine l JOIN SC_Data.SalesShipment s ON s.uid=l.salesShipmentId
 WHERE l.salesOrderId=o.uid AND CAST(s.actualShipDate AS DATE)>CAST(COALESCE(o.committedShipDate,o.requestedShipDate) AS DATE))""")
assert late == late_sql, (late, late_sql)
revenue = values("BR_RevenueByProduct", "product")
assert abs(sum(v["value"] for v in revenue) - scalar("SELECT SUM(value) FROM SC_Data.SalesOrderLine")) < 0.01
assert values("BR_HumidityHigh")[0]["value"] == 92
current = values("BR_CurrentHumidity")[0]["value"]
current_sql = scalar("""SELECT TOP 1 humidityPct FROM SC_Data.WarehouseWeather WHERE locationId='LOC-WARE-001'
 AND observedAt<TO_TIMESTAMP('2026-12-15 00:00:00','YYYY-MM-DD HH24:MI:SS') ORDER BY observedAt DESC,uid""")
assert current == current_sql, (current, current_sql)
print(f"KPIs: expiring {inventory['expiring']}/{inventory['total']} ({expiring['value']}% SCO), late sales orders {late}, booked revenue {sum(v['value'] for v in revenue):.2f}, humidity peak 92%, current {current}%")

# BI assets must be executable, not just visible in metadata.
for pivot in ("SupplierOnTime", "ExpiringInventory", "LateSalesOrders", "RevenueByProduct", "Humidity", "CurrentHumidity"):
    data = call("/api/deepsee/v3/SC/Data/PivotExecute", {"PIVOT": "BasketReady/" + pivot})
    assert data.get("Result", {}).get("CellData"), (pivot, data)
    if pivot == "ExpiringInventory":
        assert abs(data["Result"]["CellData"][0]["ValueLogical"] - 100 * inventory["expiring"] / inventory["total"]) < 0.000001
    if pivot == "LateSalesOrders":
        assert data["Result"]["CellData"][0]["ValueLogical"] == late
dashboard = "/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard"
html = call(dashboard, raw=True)
assert "Warehouse" in html and "DashboardViewer" in html, html[:500]
print("Dashboard HTTP 200: " + BASE + dashboard)

# Idempotency before any human decision.
before = counts()
assert before["WarehouseWeather"] == 432 and before["HumidityDay"] == 18, before
run_os('set sc=##class(BasketReady.Setup).Run($get(^BasketReady("appDir")))\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
after = counts()
assert before == after, (before, after)
print("Idempotent setup counts: " + json.dumps(after, sort_keys=True))

# Wait for native analysis/workflow synchronization (normally the master minute task).
deadline = time.monotonic() + 180
while True:
    found = issues()
    assert len(found) == 2, found
    if all(row["status"] in ("workflow", "closed") and len(row.get("latestAnalysis", {}).get("scenarios", [])) == 2 for row in found):
        break
    if time.monotonic() >= deadline:
        raise AssertionError(found)
    time.sleep(3)
for issue in found:
    assert {s["optionNumber"] for s in issue["latestAnalysis"]["scenarios"]} == {"A", "B"}
    assert issue["impactedObjectType"] == "HumidityDay"
    assert issue["impactedObjectId"].endswith(("20261214", "20261215"))
    options = [(s["optionNumber"], s["optionName"], s["costImpact"]) for s in issue["latestAnalysis"]["scenarios"]]
    print(f"Humidity issue {issue['uid']} ({issue['impactedObjectId']}): {issue['status']}; {options}")

# The running demo is test data. Complete one real native workflow, once.
pending = [row for row in found if row["status"] == "workflow"]
if not any(row["status"] == "closed" for row in found) and pending[0].get("processName") != "BasketReady.Process.BlockerAnalysis":
    issue = pending[0]
    call("/api/SC/scbi/v1/completeissueworkflow/" + issue["uid"],
         {"comment": "Dry-zone handling and inspection selected in runtime acceptance.", "selectedOption": "A"})
    deadline = time.monotonic() + 90
    while True:
        finished = call("/api/SC/scdata/v1/issues/" + issue["uid"])
        if finished["status"] == "closed":
            break
        if time.monotonic() >= deadline:
            raise AssertionError(finished)
        time.sleep(2)
    assert finished["latestAnalysis"]["actionTaken"] == "A"
    print("Completed native workflow A: " + issue["uid"] + " -> closed")
run_os('set sc=##class(BasketReady.Install.Runtime).Refresh()\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
assert counts()["Issue"] == 2, issues()

# Verify a real network retrieval; a replay fallback is explicitly forbidden here.
if os.environ.get("BR_VERIFY_LIVE") == "1":
    result = run_os('set payload=##class(BasketReady.Weather.Source).Fetch("live","LOC-WARE-001",0)\nset rows=##class(%DynamicArray).%FromJSON(payload)\nwrite !,"LIVE_HOURS=",rows.%Size(),!\nwrite "SMOKE_OK=",(rows.%Size()>0),!')
    print(next(line for line in result.splitlines() if line.startswith("LIVE_HOURS=")))
# Packing endpoints and atomic decision, using the same real SCO stack.
from smoke_engine import verify_engine
verify_engine(call, sql, scalar, run_os)
print("All runtime smoke checks passed.")
