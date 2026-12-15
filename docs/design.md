---
description: "Design principles, scope and roadmap of aiostancer, the asynchronous and fully typed Python client for Stancer."
---

# Design and roadmap

aiostancer is developed in the open. This page states what it aims at, what it leaves out, and what comes next. Discussion happens in the [GitHub issues](https://github.com/BiBzz/aiostancer/issues).

## Principles

1. **Async only.** No synchronous twin of the API: one way to do each thing.
2. **Objects, not URLs.** The public surface follows what you manipulate; paths and versions are details of the routing, chosen by the library.
3. **Types first.** If the type checker cannot follow it, it is not the API.
4. **Everything reachable.** Every operation Stancer publishes is either an object method or explicitly left to the raw layer, and a test keeps it that way.
5. **Generated, then reviewed.** The code is generated from Stancer's OpenAPI file; the names come from rules and from a mapping reviewed in merge requests, and the generator stops rather than guess a name.
6. **Money is not rounded.** Amounts stay integers in minor units, as the API sends them.

## Two layers

- **Operations** (`aiostancer._operations`), private: one typed method per OpenAPI operation.
- **Objects** (`aiostancer.resources`, `aiostancer.types`), public: collections, references and loaded objects, generated from the operations and `mapping.yaml`.

The [architecture](architecture.md) page details how operations become objects.

## Non goals

- A synchronous client.
- The v1 API, which the official package still speaks.
- Hosted payment pages or card forms in the browser: they belong to the front end.
- Hiding the API: `stancer.raw` reaches any path, and every object method says which call it makes.

## Roadmap

| Step | Content |
| --- | --- |
| 0.1 | Every v2 operation as objects, collections, references, actions, typed errors, retries |
| 0.2 | `wait_until(status=...)` on payment intents and payments |
| 0.3 | References from fields that name another object (`intent.customer`), `first()` and `count()` from the list `range` |
| 0.4 | Documentation examples executed by the test suite, recipes for FastAPI and task workers |

## Prior art

aiostancer stands on what others built: the [official Stancer library](https://gitlab.com/wearestancer/library/lib-python) for its error names and pagination, its siblings [aioscaleway](https://aioscaleway.businessagile.eu) and [aioovh](https://aioovh.businessagile.eu) for the conventions and the generator, [hcloud-python](https://github.com/hetznercloud/hcloud-python) for bound objects, and the [Azure SDK design guidelines](https://azure.github.io/azure-sdk/python_design.html) for paging.
