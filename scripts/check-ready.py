"""Probe application data, BI and native workflows using only the standard library."""
import base64
import json
import os
import sys
from urllib.request import Request, urlopen

base = os.environ.get("BR_BASE_URL", os.environ.get("BR_SCO_BASE", "http://webgateway:80"))
user = os.environ.get("BR_SCO_USERNAME", "SuperUser")
password = os.environ.get("BR_SCO_PASSWORD", "SYS")
auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def get(path, raw=False):
    with urlopen(Request(base + path, headers={"Authorization": auth}), timeout=5) as response:
        return response.read().decode() if raw else json.load(response)


try:
    summary = get("/api/basketready/v1/summary")
    if len(summary["kpis"]) < 6 or any(not kpi["values"] for kpi in summary["kpis"].values()):
        raise ValueError("Business KPIs are not populated")
    entry = get("/basketready/index.html", raw=True)
    if "/csp/pack/BasketReady.Home.cls" not in entry:
        raise ValueError("Packing screen entry is missing")
    dashboard = get("/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard", raw=True)
    if "DashboardViewer" not in dashboard or "Warehouse" not in dashboard:
        raise ValueError("Warehouse dashboard is not available")
    issues = get("/api/SC/scdata/v1/issues?triggerObjectId=BR_HumidityHigh&pageSize=100")
    # No alerts is valid in live mode; readiness must not require synthetic issues.
    # The summary endpoint checks the application ready flag before returning 200.
    if any(row["status"] not in ("workflow", "closed") for row in issues):
        raise ValueError("Humidity issue analysis is still preparing workflows")
    print("BasketReady ready: packing screen entry, data, KPIs, dashboard and humidity workflows")
except Exception as exc:
    print(f"BasketReady not ready: {type(exc).__name__}: {exc}", file=sys.stderr)
    sys.exit(1)
