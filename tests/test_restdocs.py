"""Host-side checks for route parsing, comment tags and dependency invalidation."""

from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/python"))
from restdocs.generator import Cache, Definition, Method, comments, generate, split_signature


class Provider:
    def __init__(self, definitions):
        self.definitions = definitions
        self.stamps = {name: 1 for name in definitions}
        self.reads = 0

    def revision(self, name):
        return self.stamps.get(name)

    def definition(self, name):
        self.reads += 1
        return self.definitions[name]

    def method(self, owner, name):
        return self.definitions[owner].methods.get(name, Method())


def provider():
    return Provider({
        "Root": Definition('''<Routes xmlns="http://www.intersystems.com/urlmap">
          <Route Url="/health" Method="GET,POST" Call="Health"/>
          <Map Prefix="/v1" Forward="Child"/>
          <Route Url="/remote/:code" Method="GET" Call="Helper:Read"/>
        </Routes>''', {"Health": Method(description="Health check.")}),
        "Child": Definition('''<Routes><Route Url="/items/:id" Method="get" Call="Item"/>
          <Map Prefix="/v2" Forward="Leaf"/></Routes>''', {"Item": Method("value:%Integer", "Read an item.\n@query asOf date Business date\n@response 200 {\"id\":7}\n@tag Inventory")}),
        "Leaf": Definition('<Routes><Route Url="/ping" Method="GET" Call="Ping"/></Routes>'),
        "Helper": Definition("", {"Read": Method("code:%String", "Shared method.", "%Status")}),
    })


def test_nested_dispatches_namespace_external_methods_and_multi_verbs():
    result, deps = generate("Root", "/api/example", provider())
    assert set(result["paths"]) == {"/health", "/v1/items/{id}", "/v1/v2/ping", "/remote/{code}"}
    assert set(result["paths"]["/health"]) == {"get", "post"}
    assert set(deps) == {"Root", "Child", "Leaf", "Helper"}
    assert result["servers"] == [{"url": "/api/example"}]
    assert result["components"]["securitySchemes"]["basicAuth"] == {"type": "http", "scheme": "basic"}
    assert result["security"] == [{"basicAuth": []}]
    assert not result["x-restdocs-warnings"]
    assert result["paths"]["/remote/{code}"]["get"]["x-iris-method"] == "Helper:Read"


def test_signature_types_are_positional_and_query_tags_are_explicit():
    result, _ = generate("Root", "/api/example", provider())
    operation = result["paths"]["/v1/items/{id}"]["get"]
    assert operation["parameters"] == [
        {"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}},
        {"name": "asOf", "in": "query", "required": False, "schema": {"type": "string", "format": "date"}, "description": "Business date"},
    ]
    assert operation["responses"]["200"]["content"]["application/json"]["example"] == {"id": 7}
    assert operation["tags"] == ["Inventory"]


def test_no_annotations_keeps_method_and_does_not_invent_http_query_parameters():
    p = provider()
    p.definitions["Root"].methods["Health"] = Method("internal:%Boolean=0")
    result, _ = generate("Root", "/api/example", p)
    operation = result["paths"]["/health"]["get"]
    assert operation["summary"] == "Health"
    assert operation["parameters"] == []
    assert "default" in operation["responses"]
    assert "Root:Health" in operation["description"]


def test_tags_keep_multiline_comments_required_queries_and_json_scalars():
    prose, queries, responses, tags, warnings = comments('''/// First line.
/// Second line.
/// @query item! string Required item
/// @query count integer Page size
/// @response 204 null
/// @response 400 {"error":"bad-input"}
/// @tag Inventory
/// @tag Read operations''')
    assert prose == "First line.\nSecond line."
    assert queries[0]["required"] and not queries[1]["required"]
    assert responses["204"]["content"]["application/json"]["example"] is None
    assert tags == ["Inventory", "Read operations"]
    assert warnings == []


@pytest.mark.parametrize("line", ["@query bad", "@query bad? string Desc", "@response 999 {}",
                                  "@response 200 broken", "@response 200 NaN", "@response 200 Infinity",
                                  "@tag ", "@unknown whatever"])
def test_malformed_annotations_warn_without_hiding_the_operation(line):
    p = provider()
    p.definitions["Root"].methods["Health"] = Method(description="Still visible.\n" + line)
    result, _ = generate("Root", "/api/example", p)
    assert result["paths"]["/health"]["get"]["summary"] == "Still visible."
    assert result["x-restdocs-warnings"]


def test_duplicate_query_parameters_are_not_emitted():
    _, queries, _, _, warnings = comments("@query a string First\n@query a string Second")
    assert len(queries) == len(warnings) == 1


def test_signature_commas_in_defaults_and_type_parameters():
    assert split_signature('a:%String="one,two",b:%Numeric(MAXVAL=100,MINVAL=1)=1,&c:%Date') == [
        ("a", {"type": "string"}), ("b", {"type": "number"}), ("c", {"type": "string", "format": "date"})]


def test_cyclic_maps_warn_and_other_routes_remain_visible():
    p = provider()
    p.definitions["Leaf"].urlmap = '<Routes><Map Prefix="/again" Forward="Root"/></Routes>'
    result, _ = generate("Root", "/api/example", p)
    assert "/health" in result["paths"]
    assert "Cyclic" in result["x-restdocs-warnings"][0]


def test_duplicate_routes_follow_first_match_and_operation_ids_are_unique():
    p = provider()
    p.definitions["Root"].urlmap = '''<Routes>
    <Route Url="/x" Method="GET,POST" Call="Health"/>
    <Route Url="/x" Method="GET" Call="Other"/>
    <Route Url="/y" Method="GET" Call="Health"/></Routes>'''
    result, _ = generate("Root", "/api/example", p)
    ids = [op["operationId"] for item in result["paths"].values() for op in item.values()]
    assert len(ids) == len(set(ids)) == 3
    assert result["paths"]["/x"]["get"]["x-iris-method"] == "Root:Health"
    assert len(result["x-restdocs-warnings"]) == 1


@pytest.mark.parametrize("changed", ["Root", "Child", "Leaf", "Helper"])
def test_cache_checks_every_dependency_and_returns_an_independent_document(changed):
    p, cache = provider(), Cache()
    first = cache.get("SC", "Root", "/api/example", p)
    reads = p.reads
    first["paths"].clear()
    assert cache.get("SC", "Root", "/api/example", p)["paths"]
    assert p.reads == reads
    p.stamps[changed] += 1
    cache.get("SC", "Root", "/api/example", p)
    assert p.reads > reads


def test_cache_picks_up_added_route_and_isolates_namespaces_servers_and_entries():
    p, cache = provider(), Cache(limit=2)
    cache.get("SC", "Root", "/api/example", p)
    p.definitions["Leaf"].urlmap = '<Routes><Route Url="/new" Method="GET" Call="New"/></Routes>'
    p.stamps["Leaf"] += 1
    assert "/v1/v2/new" in cache.get("SC", "Root", "/api/example", p)["paths"]
    cache.get("USER", "Root", "/api/example", p)
    cache.get("SC", "Root", "/another", p)
    assert len(cache.entries) == 2
    assert ("SC", "Root", "/api/example") not in cache.entries


def test_inherited_method_origin_and_superclass_are_dependencies():
    p = provider()
    p.definitions["Base"] = Definition("")
    p.stamps["Base"] = 1
    p.definitions["Child"].supers = ("Base",)
    p.definitions["Child"].methods["Item"].origin = "Base"
    _, dependencies = generate("Root", "/api/example", p)
    assert "Base" in dependencies


def test_concurrent_compile_retries_instead_of_caching_a_mixed_snapshot():
    p, cache = provider(), Cache()
    read = p.definition

    def mutate_once(name):
        value = deepcopy(read(name))
        if p.stamps["Root"] == 1:
            p.stamps["Root"] += 1
        return value

    p.definition = mutate_once
    cache.get("SC", "Root", "/api/example", p)
    assert cache.entries[("SC", "Root", "/api/example")][1]["Root"] == 2


def test_invalid_urlmap_is_an_explicit_class_specific_error():
    p = provider()
    p.definitions["Root"].urlmap = "<Routes>"
    with pytest.raises(ValueError, match="Invalid UrlMap in Root"):
        generate("Root", "/api/example", p)
