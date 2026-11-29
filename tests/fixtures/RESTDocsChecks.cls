/// Loaded only by the runtime smoke script in its isolated test stack.
Class RESTDocs.Demo.Checks Extends %RegisteredObject
{
ClassMethod Cache() As %Boolean [ Language = python ]
{
    import iris, json
    generator = iris.cls("RESTDocs.Generator")
    before = json.loads(str(generator.Generate("RESTDocs.Demo.REST", "/api/restdocs-demo")))
    assert len(before["paths"]) == 3
    source = iris.cls("%Dictionary.XDataDefinition")._OpenId("RESTDocs.Demo.REST||UrlMap")
    original = str(source.Data.Read())
    changed = original.replace("</Routes>", '<Route Url="/added" Method="GET" Call="Ping"/></Routes>')
    source.Data.Clear()
    source.Data.Write(changed)
    status = source._Save()
    assert not iris.cls("%SYSTEM.Status").IsError(status)
    # Uncompiled source edits must not describe routes that cannot run yet.
    unchanged = json.loads(str(generator.Generate("RESTDocs.Demo.REST", "/api/restdocs-demo")))
    assert "/added" not in unchanged["paths"]
    status = iris.cls("%SYSTEM.OBJ").Compile("RESTDocs.Demo.REST", "ck")
    assert not iris.cls("%SYSTEM.Status").IsError(status)
    # Same process, same cache, no installer or explicit cache clearing.
    after = json.loads(str(generator.Generate("RESTDocs.Demo.REST", "/api/restdocs-demo")))
    assert "/added" in after["paths"] and len(after["paths"]) == 4
    return True
}
}
