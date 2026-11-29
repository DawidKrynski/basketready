/// Generate OpenAPI from compiled REST metadata without a source checkout.
Class RESTDocs.Generator Extends %RegisteredObject
{
ClassMethod Generate(dispatch As %String, basePath As %String) As %String [ Language = python ]
{
    import iris, json, sys
    root = str(iris.gref("^RESTDocs")["pythonDir"])
    if root not in sys.path:
        sys.path.insert(0, root)
    from restdocs.runtime import generate
    return json.dumps(generate(dispatch, basePath))
}
}
