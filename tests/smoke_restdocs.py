"""Install and verify documentation in the current Compose worktree only."""

import base64
import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("BR_BASE_URL", "http://127.0.0.1:52773")
USER = os.environ.get("BR_SCO_USERNAME", "SuperUser")
PASSWORD = os.environ.get("BR_SCO_PASSWORD", "SYS")
AUTH = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
APP = "/home/irisowner/basketready"


def call(path, expected=200, authenticated=True, raw=False):
    request = Request(BASE + path, headers={"Authorization": AUTH} if authenticated else {})
    try:
        with urlopen(request, timeout=90) as response:
            status, body = response.status, response.read()
    except HTTPError as exc:
        status, body = exc.code, exc.read()
    assert status == expected, (path, status, body[:1000])
    return body if raw else json.loads(body)


def run_os(source):
    result = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                            input=source + "\nhalt\n", text=True, capture_output=True, cwd=ROOT, timeout=120)
    assert result.returncode == 0 and "RESTDOCS_OK=1" in result.stdout, result.stdout + result.stderr
    return result.stdout


def spec(path):
    return call("/api/docs/openapi.json?" + urlencode({"app": path}))


def main():
    run_os(f'''set sc=$system.OBJ.LoadDir("{APP}/src/cls/RESTDocs","ck",.err,1)
if $system.Status.IsError(sc) {{ do $system.Status.DisplayError(sc) halt }}
set sc=$system.OBJ.Load("{APP}/src/cls/BasketReady/Install/Docs.cls","ck")
if $system.Status.IsError(sc) {{ do $system.Status.DisplayError(sc) halt }}
set sc=##class(BasketReady.Install.Docs).Run("{APP}")
if $system.Status.IsError(sc) {{ do $system.Status.DisplayError(sc) halt }}
set sc=##class(BasketReady.Install.Docs).Run("{APP}")
if $system.Status.IsError(sc) {{ do $system.Status.DisplayError(sc) halt }}
set sc=##class(RESTDocs.Installer).Application("/api/restdocs-demo","RESTDocs.Demo.REST")
write !,"RESTDOCS_OK=",$system.Status.IsOK(sc),!''')
    apps = call("/api/docs/apps")
    assert any(row == {"path": "/api/basketready", "dispatchClass": "BasketReady.API.REST"} for row in apps)
    run_os('''set sc=##class(RESTDocs.Installer).Application("/api/basketready","RESTDocs.REST")
write !,"RESTDOCS_OK=",$system.Status.IsError(sc),!''')
    for endpoint in ("/api/docs/", "/api/docs/apps", "/api/docs/openapi.json?app=/api/basketready"):
        call(endpoint, expected=401, authenticated=False, raw=True)
    call("/api/docs/openapi.json?app=/unknown", expected=404)
    call("/api/docs/assets/not-allowed", expected=404)
    assert b"swagger-ui-bundle.js" in call("/api/docs/", raw=True)
    for asset in ("swagger-ui-bundle.js", "swagger-ui.css", "app.js", "style.css"):
        assert call("/api/docs/assets/" + asset, raw=True)
    basket = spec("/api/basketready")
    assert basket["openapi"] == "3.0.3"
    assert {"/v1/lots/next", "/v1/lots", "/v1/summary"} <= basket["paths"].keys()
    for route in ("/v1/lots/next", "/v1/lots"):
        args = {p["name"]: p for p in basket["paths"][route]["get"]["parameters"]}
        assert set(args) == {"item", "asOf", "location", "minDays"}, args
        assert args["item"]["required"] and args["item"]["in"] == "query"
        assert args["asOf"]["schema"]["format"] == "date"
        assert args["minDays"]["schema"]["type"] == "integer"
    demo = spec("/api/restdocs-demo")
    assert set(demo["paths"]) == {"/ping", "/items/{id}", "/v1/echo/{value}"}
    assert demo["paths"]["/items/{id}"]["get"]["parameters"][0]["schema"]["type"] == "integer"
    assert demo["paths"]["/items/{id}"]["get"]["parameters"][1]["schema"]["format"] == "date"
    assert call("/api/restdocs-demo/items/7?asOf=2026-12-11") == {"id": 7, "asOf": "2026-12-11"}
    assert call("/api/restdocs-demo/v1/echo/hello") == {"value": "hello"}
    try:
        run_os(f'''set sc=$system.OBJ.Load("{APP}/tests/fixtures/RESTDocsChecks.cls","ck")
if $system.Status.IsError(sc) {{ do $system.Status.DisplayError(sc) halt }}
set ok=##class(RESTDocs.Demo.Checks).Cache()
write !,"RESTDOCS_OK=",ok,!''')
        assert "/added" in spec("/api/restdocs-demo")["paths"]
        assert call("/api/restdocs-demo/added") == {"ok": True}
        print("RESTDocs cache: uncompiled edit ignored; compiled route visible in same process and over HTTP.")
    finally:
        run_os(f'''set sc=$system.OBJ.Load("{APP}/src/cls/RESTDocs/Demo/REST.cls","ck")
write !,"RESTDOCS_OK=",$system.Status.IsOK(sc),!''')
    assert "/added" not in spec("/api/restdocs-demo")["paths"]
    print(f"RESTDocs HTTP smoke passed: {len(apps)} applications; {len(basket['paths'])} BasketReady paths; 3 demo paths; UI and 4 local assets HTTP 200; unauthenticated requests HTTP 401.")


if __name__ == "__main__":
    main()
