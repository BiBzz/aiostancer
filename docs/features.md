---
description: "What aiostancer does: async down to the socket, typed models, collections, awaitable references and one method per action, across the Stancer v2 API."
---

# Features

## Async down to the socket

The official [`stancer`](https://pypi.org/project/stancer/) package sends its requests with `requests`, and keeps its configuration in a process wide singleton. Each call blocks the event loop of a FastAPI application or a task worker while it waits for Stancer.

aiostancer keeps one `httpx2.AsyncClient` per `Stancer` object, reuses its connections, and awaits every request. Two clients with two keys (test and live, or two merchants) live side by side.

## Business objects, not URLs

| You write | You get | Requests |
| --- | --- | --- |
| `stancer.payment_intents` | a collection | none |
| `stancer.payment_intents.filter(order_id="order-42")` | the same collection, narrowed | none |
| `async for i in stancer.payment_intents` | loaded objects | one per 100 items |
| `stancer.payment_intents(intent_id)` | a reference | none |
| `await stancer.payment_intents(intent_id)` | a loaded object | one |
| `await stancer.payment_intents(intent_id).capture()` | the action's result | one |
| `await stancer.payment_intents.create(amount=1999)` | the created object | one |

A loaded object is a reference too: anything that takes a reference takes an object. A reference does not load itself when printed or read, because those are synchronous; mypy flags a field read on a bare reference, and `repr()` tells which one you hold.

## Collections

Stancer is one product, so its collections hang directly off the client:

| Collection | Object | Actions and sub-collections |
| --- | --- | --- |
| `payment_intents` | `PaymentIntent` | `capture()`, `refund()`, `update()`, `delete()`; `payments`, `refunds`, `disputes` |
| `payments` | `Payment` | `capture()`, `refund()`, `update()`; `refunds`, `disputes` |
| `refunds` | `Refund` | |
| `disputes` | `Dispute` | |
| `payouts` | `Payout` | `payments`, `refunds`, `disputes` |
| `customers` | `Customer` | `update()`, `delete()`; `payment_intents`, `subscriptions` |
| `cards`, `sepa_accounts` | `Card`, `SepaAccount` | `update()`, `delete()` |
| `mandates` | `Mandate` | `download_pdf()`, `update()`, `delete()` |
| `sepa_checks` | `SepaCheck` | `generate_iban()` on the collection, for test mode |
| `addresses`, `disbursements`, `webhooks` | `Address`, `Disbursement`, `Webhook` | |

`stancer.ping()` checks the key and the connection. The full tree is on the [object tree](objects.md) page.

## Strongly typed, end to end

- Every argument, field and result is typed, and the package is checked with `mypy --strict` in CI.
- Responses are Pydantic models. Moments are `whenever.Instant`, civil dates `whenever.Date`.
- Amounts stay integers in the currency's minor unit, as Stancer sends them: `1999` is 19.99 euros. Nothing is converted, so nothing is rounded.
- Enumerations are open: a status Stancer adds after a release is accepted, instead of failing the whole response.
- An argument naming another Stancer object (`customer`, `card`, `sepa`, `payment_intent`...) takes its identifier, a reference or a loaded object.

## Reliable by default

Throttling (`429`) and transient failures (`502`, `503`, `504`, broken connections) are retried with stamina, honouring `Retry-After`. A `POST` is only retried when Stancer cannot have processed it, so a payment or a refund is never sent twice. API errors are typed (`NotFoundError`, `InvalidRequestError`, `UnauthorizedError`...) and keep Stancer's message; a request that gets no answer in time raises `StancerTimeoutError`.

## Complete

The code is generated from the OpenAPI file Stancer publishes, committed in the repository: 78 operations. Every operation is reachable, through the objects or through `stancer.raw`, and the [coverage](coverage.md) page says where. The deprecated `/v2/checkout/` and `/v2/sepa/ibanonly` routes are left to `stancer.raw`.
