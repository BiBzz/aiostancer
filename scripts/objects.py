"""Object layer: collections, references and loaded objects, on the root client."""

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any

import yaml
from operations import (
    API_CLASS,
    API_MODULE,
    GENERATED_MARKER,
    MAPPING,
    MODELS_MODULE,
    PAGING_PARAMS,
    ROOT,
    Module,
    Operation,
    Param,
    docstring,
    identifier,
    pascal,
    snake,
    write,
)
from pydantic import BaseModel

PACKAGE = ROOT / "src" / "aiostancer"
COVERAGE = ROOT / "docs" / "coverage.md"
TREE = ROOT / "docs" / "objects.md"
ITEM = re.compile(r"^\{(\w+)\}(?:\.(\w+))?$")
STANDARD_MEMBERS = {"update", "replace", "delete", "refresh"}
RESERVED_MEMBERS = (
    {name for name in dir(BaseModel) if not name.startswith("__")}
    | {"list", "dict", "set", "type", "str", "int", "float", "bool", "all", "filter"}
    | {"settings", "raw", "with_options", "aclose"}
)
BUILTIN_NAMES = {
    "Any",
    "Literal",
    "Instant",
    "Timestamp",
    "Date",
    "list",
    "dict",
    "str",
    "int",
    "float",
    "bool",
    "bytes",
    "None",
}
IRREGULAR = {"addresses": "address", "sepa": "sepa", "status": "status"}


def singular(name: str) -> str:
    head, _, last = name.rpartition("_")
    if last in IRREGULAR:
        return f"{head}_{IRREGULAR[last]}" if head else IRREGULAR[last]
    for plural, single in (("ies", "y"), ("sses", "ss"), ("xes", "x"), ("ches", "ch")):
        if name.endswith(plural):
            return name[: -len(plural)] + single
    if name.endswith("s") and not name.endswith("ss"):
        return name[:-1]
    return name


def words(name: str) -> str:
    return singular(name).replace("_", " ")


def article(text: str) -> str:
    return f"an {text}" if text[:1] in "aeiou" else f"a {text}"


def abilities(*parts: str) -> str:
    """`iterate, `filter`, or call with an identifier`, from what a collection can do."""
    kept = [part for part in parts if part]
    return ", ".join(kept[:-1]) + f", or {kept[-1]}" if len(kept) > 1 else kept[0]


@dataclass
class Resource:
    key: str
    name: str
    class_name: str
    model: str | None = None
    load: Operation | None = None
    listing: Operation | None = None
    create: Operation | None = None
    item_calls: dict[str, Operation] = field(default_factory=dict)
    collection_calls: dict[str, Operation] = field(default_factory=dict)
    children: dict[str, Operation] = field(default_factory=dict)


@dataclass
class Plan:
    resources: dict[str, Resource] = field(default_factory=dict)
    root_calls: dict[str, Operation] = field(default_factory=dict)
    coverage: list[tuple[str, str, str, str]] = field(default_factory=list)


def parse_path(path: str) -> tuple[list[str], bool, list[str]]:
    """Static segments before the item, whether there is an item, and what follows."""
    segments = [s for s in path.strip("/").split("/")[1:] if s]
    for index, segment in enumerate(segments):
        match = ITEM.match(segment)
        if match is not None:
            tail = segments[index + 1 :] + ([match.group(2)] if match.group(2) else [])
            return segments[:index], True, tail
    return segments, False, []


def list_item(module: Module, operation: Operation) -> str | None:
    """The item type of a listing: paginated items or a plain array."""
    if operation.pagination is not None:
        return operation.pagination[1]
    annotation = operation.response or ""
    return annotation[5:-1] if annotation.startswith("list[") else None


class Builder:
    def __init__(self, module: Module, mapping: dict[str, Any]) -> None:
        self.module = module
        self.mapping = mapping
        self.plan = Plan()

    def member(self, operation: Operation, tail: list[str]) -> str:
        default = identifier("_".join(snake(word) for word in tail))
        return str(self.mapping.get("members", {}).get(operation.operation_id, default))

    def place(self, operation: Operation, where: str) -> None:
        self.plan.coverage.append(
            (operation.operation_id, operation.http_method, operation.path, where)
        )

    def slot(
        self, slots: dict[str, Operation], name: str, operation: Operation
    ) -> None:
        if name in slots:
            raise SystemExit(
                f"{operation.operation_id} and {slots[name].operation_id} both "
                f"become `{name}`: rename one in mapping.yaml members"
            )
        slots[name] = operation

    def resource(self, key: str) -> Resource:
        if key not in self.plan.resources:
            collections = self.mapping.get("collections", {})
            name = str(collections.get(key, key.rsplit("/", 1)[-1]))
            class_name = str(
                self.mapping.get("classes", {}).get(key, pascal(singular(name)))
            )
            self.plan.resources[key] = Resource(key, name, class_name)
        return self.plan.resources[key]

    def build(self) -> Plan:
        raw_only = self.mapping.get("raw_only", {})
        known = {op.operation_id for op in self.module.operations}
        for section in ("raw_only", "members"):
            stale = sorted(set(self.mapping.get(section, {})) - known)
            if stale:
                raise SystemExit(f"mapping.yaml {section}: no such operation {stale}")
        kept: list[Operation] = []
        for operation in self.module.operations:
            if operation.operation_id in raw_only:
                reason = raw_only[operation.operation_id]
                self.place(operation, f"raw only: {reason}")
            elif operation.deprecated:
                raise SystemExit(
                    f"{operation.operation_id} is deprecated: "
                    "list it in mapping.yaml raw_only"
                )
            else:
                kept.append(operation)
        keys = {
            "/".join(prefix)
            for prefix, has_item, _ in map(parse_path, (op.path for op in kept))
            if has_item
        }
        for operation in kept:
            self.assign(operation, keys)
        stale = sorted(
            set(self.mapping.get("collections", {})) - set(self.plan.resources)
        )
        if stale:
            raise SystemExit(f"mapping.yaml collections: no such collection {stale}")
        for resource in self.plan.resources.values():
            resource.model = self.resource_model(resource)
        self.check_names()
        return self.plan

    def assign(self, operation: Operation, keys: set[str]) -> None:
        prefix, has_item, tail = parse_path(operation.path)
        verb = operation.http_method
        if has_item:
            resource = self.resource("/".join(prefix))
            if not tail:
                if verb == "GET" and resource.load is None:
                    resource.load = operation
                    self.place(operation, f"await stancer.{resource.name}(id)")
                    return
                standard = {"PATCH": "update", "PUT": "replace", "DELETE": "delete"}
                if verb in standard:
                    name = standard[verb]
                    self.slot(resource.item_calls, name, operation)
                    self.place(operation, f"stancer.{resource.name}(id).{name}()")
                    return
            name = self.member(operation, tail or [operation.method_name])
            if verb == "GET" and list_item(self.module, operation) is not None:
                self.slot(resource.children, name, operation)
                self.place(
                    operation, f"async for x in stancer.{resource.name}(id).{name}"
                )
            else:
                self.slot(resource.item_calls, name, operation)
                self.place(operation, f"stancer.{resource.name}(id).{name}()")
            return
        owner = max(
            (key for key in keys if prefix[: len(key.split("/"))] == key.split("/")),
            key=len,
            default=None,
        )
        if owner is None:
            name = self.member(operation, prefix)
            self.slot(self.plan.root_calls, name, operation)
            self.place(operation, f"stancer.{name}()")
            return
        resource = self.resource(owner)
        rest = prefix[len(owner.split("/")) :]
        if not rest and verb == "GET" and resource.listing is None:
            resource.listing = operation
            self.place(operation, f"async for x in stancer.{resource.name}")
        elif not rest and verb == "POST" and resource.create is None:
            resource.create = operation
            self.place(operation, f"stancer.{resource.name}.create()")
        else:
            name = self.member(operation, rest or [operation.method_name])
            self.slot(resource.collection_calls, name, operation)
            self.place(operation, f"stancer.{resource.name}.{name}()")

    def resource_model(self, resource: Resource) -> str | None:
        if resource.load is not None and resource.load.response in self.module.models:
            return resource.load.response
        if resource.listing is not None:
            return list_item(self.module, resource.listing)
        return None

    def check_names(self) -> None:
        problems: list[str] = []
        for name, count in Counter(
            r.name for r in self.plan.resources.values()
        ).items():
            if count > 1:
                problems.append(f"two collections named {name}")
        roots = {r.name for r in self.plan.resources.values()} | set(
            self.plan.root_calls
        )
        problems += [f"{name} is reserved" for name in roots & RESERVED_MEMBERS]
        for resource in self.plan.resources.values():
            members = {*resource.item_calls, *resource.children, "refresh"}
            fields = set()
            if resource.model in self.module.models:
                fields = {f.name for f in self.module.models[resource.model].fields}
            for name in sorted(members & fields):
                problems.append(
                    f"{resource.name}: `{name}` is both a field and a member, "
                    "rename one in mapping.yaml fields or members"
                )
            for name in sorted(
                (set(resource.item_calls) - STANDARD_MEMBERS) & RESERVED_MEMBERS
            ):
                problems.append(f"{resource.name}: `{name}` is reserved")
        if problems:
            raise SystemExit("Name clashes:\n  " + "\n  ".join(problems))


class Renderer:
    """Writes resources.py and types.py."""

    def __init__(self, plan: Plan, module: Module) -> None:
        self.plan = plan
        self.module = module
        self.bound = {
            r.model: r for r in plan.resources.values() if r.model is not None
        }
        self.aliases: set[str] = set()
        self.public_used: set[str] = set()
        self.public = self.type_names()

    def type_names(self) -> dict[str, str]:
        classes = {r.class_name for r in self.plan.resources.values()}
        classes |= {f"{name}Ref" for name in classes} | {
            f"{name}Collection" for name in classes
        }
        names = [
            name
            for name in (*self.module.models, *self.module.enums, *self.module.aliases)
            if name not in self.bound
        ]
        proposed = {name: re.sub(r"Out(List)?$", r"\1", name) for name in names}
        counts = Counter(proposed.values())
        return {
            name: public
            if counts[public] == 1
            and public not in classes
            and public not in names
            or public == name
            else name
            for name, public in proposed.items()
        }

    def rename(self, annotation: str) -> str:
        def replace(match: re.Match[str]) -> str:
            word = match.group(0)
            if word in BUILTIN_NAMES:
                return word
            if word in self.bound:
                self.aliases.add(word)
                return f"_{word}"
            if word in self.public:
                self.public_used.add(self.public[word])
                return self.public[word]
            return word

        return re.sub(r"[A-Za-z_][A-Za-z0-9_]*", replace, annotation)

    def reachable(self) -> dict[str, str]:
        """The types a user meets: in a signature, or in the fields of an object."""
        private = {
            name for name, public in self.public.items() if public in self.public_used
        }
        pending = [*private, *self.bound]
        while pending:
            name = pending.pop()
            model = self.module.models.get(name)
            annotations = [f.annotation for f in model.fields] if model else []
            annotations.append(self.module.aliases.get(name, ""))
            for annotation in annotations:
                for word in re.findall(r"\w+", annotation):
                    if word in self.public and word not in private:
                        private.add(word)
                        pending.append(word)
        return {name: self.public[name] for name in private}

    def render_types(self) -> str:
        exported = self.reachable()
        lines = [GENERATED_MARKER, f"from {MODELS_MODULE} import ("]
        lines += [
            f"    {name}," if name == public else f"    {name} as {public},"
            for name, public in sorted(exported.items())
        ]
        lines += [")", "", "__all__ = ["]
        lines += [f"    {public!r}," for public in sorted(exported.values())]
        lines.append("]")
        return "\n".join(lines) + "\n"

    def signature(self, params: list[Param]) -> list[str]:
        lines: list[str] = []
        for param in sorted(params, key=lambda p: not p.required):
            name = param.public or param.name
            annotation = self.rename(param.annotation)
            if param.reference:
                annotation = annotation.removesuffix(" | None") + " | _Ref[Any]"
            if param.required:
                lines.append(f"{name}: {annotation}")
            else:
                if not annotation.endswith("| None") and annotation != "Any":
                    annotation += " | None"
                lines.append(f"{name}: {annotation} = None")
        return lines

    @staticmethod
    def argument(param: Param) -> str:
        public = param.public or param.name
        if not param.reference:
            return f"{param.name}={public}"
        if param.annotation.removesuffix(" | None") != "str":
            return f"{param.name}=_reference({public})"
        value = f"_identifier({public})"
        if not param.required:
            value = f"None if {public} is None else {value}"
        return f"{param.name}={value}"

    def call(self, operation: Operation, params: list[Param], key: str) -> str:
        arguments = [
            f"{p.name}=_required({key}, 'id')"
            for p in operation.params
            if p.location == "path"
        ]
        arguments += [self.argument(param) for param in params]
        return (
            f"self._session.api(_API).{operation.method_name}({', '.join(arguments)})"
        )

    def doc(self, operation: Operation, indent: str = "        ") -> list[str]:
        text = docstring(
            operation.summary,
            operation.description
            if operation.description != operation.summary
            else None,
            indent=indent,
        ).rstrip("\n")
        return [text] if text else []

    def result(self, operation: Operation, expression: str) -> tuple[str, str]:
        annotation = operation.response
        if annotation is None:
            return "None", f"        await {expression}"
        resource = self.bound.get(annotation)
        if resource is not None:
            return (
                resource.class_name,
                f"        return {resource.class_name}._from(self._session, await {expression})",
            )
        model = self.module.models.get(annotation)
        owner = next(
            (r for r in self.plan.resources.values() if r.create is operation), None
        )
        if (
            owner is not None
            and model is not None
            and [f.wire for f in model.fields] == ["id"]
        ):
            ref = f"{owner.class_name}Ref"
            return (
                ref,
                f"        data = await {expression}\n"
                f"        return {ref}._of(self._session, {{'id': data.id}})",
            )
        return self.rename(annotation), f"        return await {expression}"

    def method(
        self, name: str, operation: Operation, key: str, model: str | None = None
    ) -> list[str]:
        renamed = self.module.field_names
        params = [
            replace(p, public=renamed.get(f"{model}.{p.wire}", ""))
            if p.location == "body"
            else p
            for p in operation.params
            if p.location != "path"
        ]
        expression = self.call(operation, params, key)
        annotation, statement = self.result(operation, expression)
        signature = self.signature(params)
        if signature:
            out = ["", f"    async def {name}(", "        self,", "        *,"]
            out += [f"        {line}," for line in signature]
            out.append(f"    ) -> {annotation}:")
        else:
            out = ["", f"    async def {name}(self) -> {annotation}:"]
        out += self.doc(operation)
        out.append(statement)
        return out

    def filter_method(self, listing: Operation, collection: str) -> list[str]:
        params = [
            p
            for p in listing.params
            if p.location == "query" and p.wire not in PAGING_PARAMS
        ]
        if not params:
            return []
        out = ["", "    def filter(", "        self,", "        *,"]
        out += [f"        {line}," for line in self.signature(params)]
        out.append(f"    ) -> {collection}:")
        out.append(
            '        """The same collection, narrowed to the items matching these criteria."""'
        )
        out.append(
            f"        return self._narrowed({', '.join(self.argument(p) for p in params)})"
        )
        return out

    def items_method(self, listing: Operation, key: str) -> tuple[list[str], str]:
        item = list_item(self.module, listing)
        assert item is not None
        resource = self.bound.get(item)
        if resource is not None:
            yielded = resource.class_name
            convert = f"{yielded}._from(self._session, data)"
        else:
            yielded = self.rename(item)
            convert = "data"
        arguments = [
            f"{p.name}=_required({key}, 'id')"
            for p in listing.params
            if p.location == "path"
        ]
        out = ["", f"    async def _items(self) -> AsyncIterator[{yielded}]:"]
        api = f"self._session.api(_API).{listing.method_name}"
        if listing.pagination is not None:
            arguments += [
                "**self._criteria",
                "limit=self._session.client.settings.page_size",
            ]
            out.append(f"        async for data in {api}_iter({', '.join(arguments)}):")
        else:
            arguments.append("**self._criteria")
            out.append(f"        for data in await {api}({', '.join(arguments)}):")
        out.append(f"            yield {convert}")
        return out, yielded

    def render_resource(self, resource: Resource) -> list[str]:
        ref = f"{resource.class_name}Ref"
        loaded = resource.class_name if resource.model in self.module.models else None
        title = words(resource.name)
        target = repr(loaded) if loaded else "Any"
        out = ["", "", f"class {ref}(_Ref[{target}]):"]
        out.append(f'    """{article(title).capitalize()} known by its identifier."""')
        if resource.load is not None and loaded:
            expression = self.call(resource.load, [], "self._key")
            out += ["", f"    async def _load(self) -> {loaded}:"]
            out.append(
                f"        return {loaded}._from(self._session, await {expression})"
            )
        for name, operation in sorted(resource.item_calls.items()):
            out += self.method(name, operation, "self._key", resource.model)
        children: list[str] = []
        for name, operation in sorted(resource.children.items()):
            child = f"{resource.class_name}{pascal(singular(name))}Collection"
            out += [
                "",
                "    @property",
                f"    def {name}(self) -> {child}:",
                f"        return {child}(self._session, self._key)",
            ]
            children += self.child_collection(resource, name, operation, child)
        if loaded and resource.model:
            alias = self.rename(resource.model)
            out += ["", "", f"class {loaded}({alias}, {ref}):"]
            out.append(f'    """{article(title).capitalize()}, loaded."""')
            out += [
                "",
                "    @classmethod",
                f"    def _from(cls, session: _Session, data: {alias}) -> Self:",
                "        return _bind(cls, session, data, {'id': _text(data.id)})",
            ]
        out += self.collection(resource, ref, loaded)
        return out + children

    def child_collection(
        self, resource: Resource, name: str, listing: Operation, child: str
    ) -> list[str]:
        items, yielded = self.items_method(listing, "self._scope")
        out = ["", "", f"class {child}(_Collection[{yielded!r}]):"]
        narrowing = self.filter_method(listing, child)
        can = abilities("iterate", "`filter`" if narrowing else "")
        out.append(
            f'    """The {name.replace("_", " ")} of {article(words(resource.name))}: {can}."""'
        )
        out += narrowing
        return out + items

    def collection(self, resource: Resource, ref: str, loaded: str | None) -> list[str]:
        collection = f"{resource.class_name}Collection"
        if resource.listing is not None:
            items, yielded = self.items_method(resource.listing, "self._scope")
        else:
            items, yielded = [], loaded or "Any"
        target = "Any" if yielded == "Any" else repr(yielded)
        out = ["", "", f"class {collection}(_Collection[{target}]):"]
        narrowing = (
            self.filter_method(resource.listing, collection) if resource.listing else []
        )
        can = abilities(
            "iterate" if resource.listing else "",
            "`filter`" if narrowing else "",
            "call with an identifier",
        )
        out.append(f'    """Every {words(resource.name)}: {can}."""')
        argument = f"{snake(singular(resource.name))}_id"
        out += [
            "",
            f"    def __call__(self, {argument}: str, /) -> {ref}:",
            f"        return {ref}._of(self._session, {{'id': _identifier({argument})}})",
        ]
        out += narrowing
        out += items
        if resource.create is not None:
            out += self.method("create", resource.create, "self._scope", resource.model)
        for name, operation in sorted(resource.collection_calls.items()):
            out += self.method(name, operation, "self._scope")
        return out

    def render_resources(self) -> str:
        body: list[str] = []
        resources = sorted(self.plan.resources.values(), key=lambda r: r.name)
        for resource in resources:
            body += self.render_resource(resource)
        body += ["", "", "class StancerCollections:"]
        body.append(
            '    """Every collection of the Stancer API, as an attribute of the client."""'
        )
        body += ["", "    _session: _Session"]
        for resource in resources:
            body += [
                "",
                "    @cached_property",
                f"    def {resource.name}(self) -> {resource.class_name}Collection:",
                f"        return {resource.class_name}Collection(self._session)",
            ]
        for name, operation in sorted(self.plan.root_calls.items()):
            body += self.method(name, operation, "{}")
        header = [GENERATED_MARKER, "from __future__ import annotations", ""]
        header += [
            "from collections.abc import AsyncIterator",
            "from functools import cached_property",
            "from typing import Any, Self",
            "",
            "from whenever import Date, Instant",
            "",
            "from aiostancer._models import Timestamp",
            "from aiostancer._objects import Collection as _Collection, Ref as _Ref, "
            "Session as _Session, bind as _bind, identifier as _identifier, "
            "reference as _reference, required as _required, text as _text",
            f"from {API_MODULE} import {API_CLASS} as _API",
        ]
        if self.aliases:
            header.append(f"from {MODELS_MODULE} import (")
            header += [f"    {name} as _{name}," for name in sorted(self.aliases)]
            header.append(")")
        if self.public_used:
            header.append("from aiostancer.types import (")
            header += [f"    {name}," for name in sorted(self.public_used)]
            header.append(")")
        return "\n".join(header + body) + "\n"


def render_coverage(plan: Plan) -> str:
    lines = [
        "---",
        'description: "Where each Stancer API operation lives in the object layer of aiostancer, generated from the Stancer OpenAPI specification."',
        "---",
        "",
        "# Coverage",
        "",
        "Generated by scripts/generate.py: where every operation lives.",
        "",
        "| Operation | Method | Path | Object layer |",
        "|---|---|---|---|",
    ]
    for operation_id, verb, path, where in sorted(
        plan.coverage, key=lambda r: (r[2], r[1])
    ):
        lines.append(f"| {operation_id} | {verb} | `{path}` | `{where}` |")
    return "\n".join(lines) + "\n"


def render_tree(plan: Plan) -> str:
    lines = [
        "---",
        'description: "The object tree of aiostancer: every collection, reference and action, generated from the Stancer OpenAPI specification."',
        "---",
        "",
        "# Object tree",
        "",
        "Generated by scripts/generate.py from specs/ and mapping.yaml.",
        "",
    ]
    for resource in sorted(plan.resources.values(), key=lambda r: r.name):
        members = sorted(
            [*resource.item_calls, *resource.collection_calls]
            + (["create"] if resource.create else [])
        )
        detail = f" ({', '.join(members)})" if members else ""
        lines.append(
            f"- `stancer.{resource.name}`: `{resource.class_name}`, from `/v2/{resource.key}`{detail}"
        )
        for name in sorted(resource.children):
            lines.append(f"    - `{name}`")
    if plan.root_calls:
        lines.append(
            f"- methods: {', '.join(f'`stancer.{name}()`' for name in sorted(plan.root_calls))}"
        )
    return "\n".join(lines) + "\n"


def generate(module: Module) -> list[str]:
    mapping = yaml.safe_load(MAPPING.read_text(encoding="utf-8")) or {}
    plan = Builder(module, mapping).build()
    renderer = Renderer(plan, module)
    resources = renderer.render_resources()
    write(PACKAGE / "types.py", renderer.render_types())
    write(PACKAGE / "resources.py", resources)
    write(COVERAGE, render_coverage(plan))
    write(TREE, render_tree(plan))
    return [str(PACKAGE / "types.py"), str(PACKAGE / "resources.py")]
