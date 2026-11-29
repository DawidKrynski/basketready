"""Pure UrlMap, method signature and comment parsing. No IRIS dependency."""

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
import re
from xml.etree import ElementTree as ET


@dataclass
class Method:
    signature: str = ""
    description: str = ""
    returns: str = ""
    origin: str = ""


@dataclass
class Definition:
    urlmap: str
    methods: dict[str, Method] = field(default_factory=dict)
    supers: tuple[str, ...] = ()
    description: str = ""


def schema(kind):
    kind = kind.removeprefix("%Library.").removeprefix("%").lower()
    if kind in {"date", "timestamp", "datetime", "date-time"}:
        return {"type": "string", "format": "date" if kind == "date" else "date-time"}
    if kind in {"integer", "biginteger", "smallint", "int"}:
        return {"type": "integer"}
    if kind in {"numeric", "decimal", "double", "float", "number"}:
        return {"type": "number"}
    if kind in {"boolean", "bool"}:
        return {"type": "boolean"}
    return {"type": "string"}


def split_signature(signature):
    """Split FormalSpec without splitting quoted defaults or type parameters."""
    parts, start, depth, quoted = [], 0, 0, False
    for index, char in enumerate(signature):
        if char == '"':
            quoted = not quoted
        elif not quoted:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                parts.append(signature[start:index])
                start = index + 1
    parts.append(signature[start:])
    result = []
    for part in parts:
        match = re.match(r"\s*(?:[&*]|(?:ByRef|Output)\s+)?([%\w]+)\s*(?::|\s+As\s+)\s*([%.\w]+)", part, re.I)
        if match:
            result.append((match[1], schema(match[2])))
    return result


def comments(text):
    """Tags occupy one line; malformed tags are reported without hiding routes."""
    prose, queries, responses, tags, warnings = [], [], {}, [], []
    for raw in text.splitlines():
        line = re.sub(r"^\s*///\s?", "", raw).strip()
        if not line.startswith("@"):
            prose.append(line)
            continue
        tag, _, value = line.partition(" ")
        try:
            if tag == "@query":
                name, kind, description = value.split(maxsplit=2)
                required = name.endswith("!")
                name = name.removesuffix("!")
                if not re.fullmatch(r"[A-Za-z_][\w.-]*", name):
                    raise ValueError("invalid parameter name")
                if any(q["name"] == name for q in queries):
                    raise ValueError("duplicate query parameter")
                queries.append(dict(name=name, **{"in": "query"}, required=required,
                                    schema=schema(kind), description=description))
            elif tag == "@response":
                status, example = value.split(maxsplit=1)
                if not re.fullmatch(r"[1-5][0-9]{2}|default", status):
                    raise ValueError("invalid response status")
                def invalid_constant(value):
                    raise ValueError("Non-JSON numeric constant: " + value)

                responses[status] = {"description": "Documented response", "content": {
                    "application/json": {"example": json.loads(example, parse_constant=invalid_constant)}}}
            elif tag == "@tag":
                if not value.strip():
                    raise ValueError("empty tag")
                tags.append(value.strip())
            else:
                warnings.append(f"Unsupported comment tag: {tag}")
        except (ValueError, TypeError) as exc:
            warnings.append(f"Invalid {tag}: {exc}")
    return "\n".join(prose).strip(), queries, responses, tags, warnings


def join_path(prefix, suffix):
    return prefix.rstrip("/") + (suffix if suffix.startswith("/") else "/" + suffix)


def generate(dispatch, base_path, provider):
    """Provider exposes definition(name), method(class, name), revision(name)."""
    definitions, dependencies, paths, warnings = {}, {}, {}, []

    def remember(name):
        if name not in dependencies:
            dependencies[name] = provider.revision(name)

    def definition(name):
        if name not in definitions:
            remember(name)
            definitions[name] = provider.definition(name)
            for parent in definitions[name].supers:
                definition(parent)
        return definitions[name]

    def visit(name, prefix="", stack=()):
        if name in stack:
            warnings.append("Cyclic dispatch Map: " + " -> ".join((*stack, name)))
            return
        if len(stack) >= 32:
            warnings.append("Dispatch nesting exceeds 32 classes: " + name)
            return
        current = definition(name)
        if not current.urlmap:
            warnings.append("No UrlMap found for " + name)
            return
        try:
            root = ET.fromstring(current.urlmap)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid UrlMap in {name}: {exc}") from exc

        def walk(element, current_prefix):
            kind = element.tag.rsplit("}", 1)[-1]
            attrs = element.attrib
            if kind == "Map":
                mapped = join_path(current_prefix, attrs.get("Prefix", ""))
                if attrs.get("Forward"):
                    visit(attrs["Forward"], mapped, (*stack, name))
                else:
                    for child in element:
                        walk(child, mapped)
            elif kind == "Route":
                raw_path = join_path(current_prefix, attrs.get("Url", ""))
                path = re.sub(r":([A-Za-z_%][\w%]*)", r"{\1}", raw_path)
                target = attrs.get("Call", "")
                owner, method_name = target.split(":", 1) if ":" in target else (name, target)
                remember(owner)
                definition(owner)
                method = provider.method(owner, method_name)
                if method.origin:
                    definition(method.origin)
                prose, queries, responses, tags, issues = comments(method.description)
                warnings.extend(f"{owner}:{method_name}: {issue}" for issue in issues)
                if not method_name:
                    warnings.append("Route has no Call: " + raw_path)
                params = []
                formal = split_signature(method.signature)
                names = re.findall(r"\{([^}]+)\}", path)
                for index, param in enumerate(dict.fromkeys(names)):
                    # IRIS passes captured path arguments positionally.
                    typed = formal[index][1] if index < len(formal) else {"type": "string"}
                    params.append({"name": param, "in": "path", "required": True, "schema": typed})
                verbs = re.split(r"[,\s]+", attrs.get("Method", "GET").lower().strip())
                for verb in verbs:
                    if verb not in {"get", "post", "put", "patch", "delete", "head", "options", "trace"}:
                        warnings.append(f"Unsupported HTTP method {verb}: {raw_path}")
                        continue
                    if verb in paths.get(path, {}):
                        warnings.append(f"Duplicate operation (first route wins): {verb} {path}")
                        continue
                    identity = f"{owner}:{method_name}:{verb}:{path}"
                    operation = {
                        "operationId": re.sub(r"\W", "_", owner + "_" + method_name) + "_" + hashlib.sha256(identity.encode()).hexdigest()[:12],
                        "summary": prose.splitlines()[0] if prose else method_name or target or "Route",
                        "description": prose or f"Calls {owner}:{method_name}.",
                        "tags": tags or [owner],
                        "parameters": params + queries,
                        "responses": responses or {"default": {"description": "Response returned by the dispatch method; no response annotation."}},
                        "x-iris-method": f"{owner}:{method_name}",
                        "x-iris-signature": method.signature,
                        "x-iris-return-type": method.returns,
                        "x-iris-route": raw_path,
                    }
                    paths.setdefault(path, {})[verb] = operation
            else:
                for child in element:
                    walk(child, current_prefix)

        walk(root, prefix)

    visit(dispatch)
    document = {
        "openapi": "3.0.3",
        "info": {"title": dispatch, "version": "1.0.0", "description": definitions[dispatch].description or "Generated from the compiled IRIS dispatch class."},
        "servers": [{"url": base_path}],
        "paths": paths,
        "components": {"securitySchemes": {"basicAuth": {"type": "http", "scheme": "basic"}}},
        "security": [{"basicAuth": []}],
        "tags": [{"name": tag} for tag in sorted({tag for item in paths.values() for operation in item.values() for tag in operation["tags"]})],
        "x-restdocs-warnings": warnings,
    }
    return document, dependencies


class Cache:
    """Bounded per-process cache; check all dependency compile stamps on every hit."""

    def __init__(self, limit=32):
        self.entries = OrderedDict()
        self.limit = limit

    def get(self, namespace, dispatch, base_path, provider):
        key = namespace, dispatch, base_path
        cached = self.entries.get(key)
        if cached and all(provider.revision(name) == stamp for name, stamp in cached[1].items()):
            self.entries.move_to_end(key)
            return deepcopy(cached[0])
        # A concurrent compiler must not leave a stale snapshot in the cache.
        for attempt in range(3):
            document, dependencies = generate(dispatch, base_path, provider)
            if all(provider.revision(name) == stamp for name, stamp in dependencies.items()):
                self.entries[key] = document, dependencies
                self.entries.move_to_end(key)
                while len(self.entries) > self.limit:
                    self.entries.popitem(last=False)
                return deepcopy(document)
        raise RuntimeError("Classes changed during documentation generation; retry the request")
