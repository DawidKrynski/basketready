"""IRIS metadata adapter. Runtime data and assets belong only to RESTDocs."""

import json
from pathlib import Path

from .generator import Cache, Definition, Method

_cache = Cache()


class IRISProvider:
    def __init__(self):
        import iris
        self.iris = iris

    def revision(self, name):
        rows = list(self.iris.sql.exec(
            "SELECT TimeChanged FROM %Dictionary.CompiledClass WHERE Name=?", name))
        return tuple(str(value) for value in rows[0]) if rows else None

    def definition(self, name):
        obj = self.iris.cls("%Dictionary.CompiledClass")._OpenId(name)
        if obj is None or isinstance(obj, str):
            raise ValueError("Compiled class not found: " + name)
        xdata = self.iris.cls("%Dictionary.CompiledXData")._OpenId(name + "||UrlMap")
        xml = ""
        if xdata is not None and not isinstance(xdata, str):
            stream = xdata.Data
            stream.Rewind()
            chunks = []
            while not stream.AtEnd:
                chunks.append(str(stream.Read(32000)))
            xml = "".join(chunks)
        supers = tuple(parent.strip() for parent in str(obj.Super or "").split(",") if parent.strip())
        return Definition(xml, supers=supers, description=str(obj.Description or ""))

    def method(self, owner, name):
        obj = self.iris.cls("%Dictionary.CompiledMethod")._OpenId(owner + "||" + name)
        if obj is None or isinstance(obj, str):
            return Method(description=f"Calls {owner}:{name}. Method metadata is unavailable.")
        return Method(str(obj.FormalSpec or ""), str(obj.Description or ""),
                      str(obj.ReturnType or ""), str(obj.Origin or ""))

    def is_rest(self, name):
        rows = list(self.iris.sql.exec(
            "SELECT PrimarySuper FROM %Dictionary.CompiledClass WHERE Name=?", name))
        return bool(rows and "~%CSP.REST~" in str(rows[0][0]))


def applications():
    import iris
    provider = IRISProvider()
    return [app for app in json.loads(str(iris.cls("RESTDocs.Catalog").JSON()))
            if app["dispatchClass"] != "RESTDocs.REST" and provider.is_rest(app["dispatchClass"])]


def generate(dispatch, base_path):
    import iris
    if not base_path.startswith("/") or base_path.startswith("//"):
        raise ValueError("The server must be a same-origin application path")
    provider = IRISProvider()
    if not provider.is_rest(dispatch):
        raise ValueError("Not a compiled %CSP.REST dispatch class: " + dispatch)
    return _cache.get(str(iris.system.Process.NameSpace()), dispatch, base_path, provider)


def spec(app_path):
    app = next((app for app in applications() if app["path"] == app_path), None)
    if app is None:
        return {"status": 404, "body": {"error": "unknown-application"}}
    try:
        return {"status": 200, "body": generate(app["dispatchClass"], app["path"])}
    except (ValueError, RuntimeError) as exc:
        return {"status": 422, "body": {"error": "documentation-unavailable", "message": str(exc)}}


def check_install(python_dir):
    root = Path(python_dir).resolve()
    for filename in ("generator.py", "runtime.py", "assets/index.html", "assets/app.js",
                     "assets/swagger-ui-bundle.js", "assets/swagger-ui.css", "assets/LICENSE"):
        if not (root / "restdocs" / filename).is_file():
            raise ValueError("Missing RESTDocs package file: " + filename)
    return str(root)
