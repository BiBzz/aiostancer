# aiostancer

Asynchronous, fully typed Python client for the
[Stancer payment API](https://docs.stancer.com), built on
[httpx2](https://pypi.org/project/httpx2/), [pydantic](https://docs.pydantic.dev/)
and [whenever](https://whenever.readthedocs.io/).

**Documentation**: https://aiostancer.businessagile.eu

aiostancer is an unofficial library: it is not affiliated with, endorsed by or
supported by Stancer.

```python
from aiostancer import Stancer
from aiostancer.types import Currency, PaymentIntentStatus


async def main(stancer: Stancer) -> None:
    async with stancer:
        intent = await stancer.payment_intents.create(
            amount=1999, currency=Currency.EUR, auto_capture=False
        )
        print(intent.url)  # send the customer there to pay

        intent = await stancer.payment_intents(intent.id)  # load
        if intent.status is PaymentIntentStatus.AUTHORIZED:
            await intent.capture()

        await stancer.payment_intents(intent.id).refund(amount=500)

        async for payment in stancer.payments.filter(order_id="order-42"):
            print(payment.id, payment.amount, payment.status)
```

## Why it exists

The official [`stancer`](https://pypi.org/project/stancer/) package is
synchronous: it sends its requests with `requests`, so each call blocks the
event loop of a FastAPI application or a task worker while it waits for
Stancer. Its objects are configured through a process wide singleton.

`aiostancer` is asynchronous down to the socket and follows the conventions of
its siblings [aioscaleway](https://pypi.org/project/aioscaleway/) and
[aioovh](https://pypi.org/project/aioovh/):

- **collections** you iterate with `async for`, narrowed with `filter()`, every
  page read for you;
- **references** (`stancer.payment_intents(intent_id)`) that act without a
  request to read them first, and that `await` loads;
- **objects** that are references too, with typed fields;
- **one method per action**: `payment_intent.capture()`,
  `payment_intent.refund(amount=...)`, `mandate.download_pdf()`;
- **sub-collections** under their parent: `customer.payment_intents`,
  `payment_intent.refunds`, `payout.payments`.

Everything is generated from the OpenAPI file Stancer publishes, committed in
[`specs/`](https://github.com/BiBzz/aiostancer/tree/development/specs): the 78 operations of the v2 API. Every operation is
reachable, either through the objects or through `stancer.raw`, and
[the coverage page](https://aiostancer.businessagile.eu/coverage/) says where.

## Installation

```bash
uv add aiostancer
```

Python 3.12 or later.

## Usage

### Client

```python
from aiostancer import Stancer


def connect() -> tuple[Stancer, Stancer]:
    stancer = Stancer(secret_key="stest_...")
    live = stancer.with_options(secret_key="sprod_...")  # same connections
    return stancer, live
```

Every value left out is read from the environment: `STANCER_SECRET_KEY`, and
`STANCER_API_URL` (`https://api.stancer.com` by default). Stancer tells test
from live by the key itself (`stest_...` or `sprod_...`). Use the client as an
async context manager, or call `await stancer.aclose()`.

### Collections, references, objects

| You write | You get | Requests |
| --- | --- | --- |
| `stancer.customers` | a collection | none |
| `stancer.customers.filter(email="a@example.com")` | the same collection, narrowed | none |
| `async for c in stancer.customers` | loaded objects | one per 100 items |
| `stancer.customers(customer_id)` | a reference | none |
| `await stancer.customers(customer_id)` | a loaded object | one |
| `await stancer.payment_intents(intent_id).capture()` | the action's result | one |
| `await stancer.customers.create(email=..., name=...)` | the created object | one |

A loaded object is also a reference: anything that takes a reference takes an
object. It cannot load itself when printed or read, because those are
synchronous; mypy flags a field read on a bare reference. `repr()` tells which
one you hold.

Sub-resources hang off their parent:

```python
from aiostancer import Stancer


async def sub_resources(
    stancer: Stancer, customer_id: str, intent_id: str, mandate_id: str
) -> bytes:
    async for intent in stancer.customers(customer_id).payment_intents:
        print(intent.id, intent.status)
    async for refund in stancer.payment_intents(intent_id).refunds:
        print(refund.id, refund.amount)
    pdf: bytes = await stancer.mandates(mandate_id).download_pdf()
    return pdf
```

An argument naming another Stancer object (`customer`, `card`, `sepa`...)
takes its identifier, a reference or a loaded object:

```python
from aiostancer import Stancer
from aiostancer.resources import PaymentIntent


async def charge_new_customer(stancer: Stancer) -> PaymentIntent:
    customer = await stancer.customers.create(email="a@example.com", name="Arthur")
    intent = await stancer.payment_intents.create(amount=1999, customer=customer)
    return intent
```

The full tree is in [the objects page](https://aiostancer.businessagile.eu/objects/).

### Amounts and dates

Amounts are integers in the currency's minor unit, as the API sends them:
`1999` is 19.99 euros. aiostancer does not convert them, so that nothing is
rounded on the way. Dates are `whenever.Instant`, civil dates (a birth date,
a bank date) `whenever.Date`.

### Types

Enumerations and nested models live in `aiostancer.types`, the objects in
`aiostancer.resources`:

```python
from aiostancer.resources import PaymentIntent
from aiostancer.types import Currency, PaymentIntentStatus, PaymentMethod
```

Enumerations are open: a status Stancer adds later is accepted instead of
failing the response.

### Errors

```python
from aiostancer import NotFoundError, Stancer, StancerAPIError


async def load(stancer: Stancer, intent_id: str) -> None:
    try:
        await stancer.payment_intents(intent_id)
    except NotFoundError:
        ...
    except StancerAPIError as error:
        print(error.status_code, error.message)
```

`InvalidRequestError` (422) lists what the API refused in `error.errors`.
`StancerTransportError` reports a request that got no answer, and its subclass
`StancerTimeoutError` one that got no answer in time. Throttling and transient
failures are retried with [stamina](https://stamina.hynek.me/), honouring
`Retry-After`; a `POST` is only retried when Stancer cannot have processed it,
so a payment is never sent twice.

### The raw layer

`stancer.raw` is the underlying client, for a call the objects do not cover,
such as the deprecated `/v2/checkout/` routes:

```python
from typing import Any

from aiostancer import Stancer


async def list_checkouts(stancer: Stancer) -> Any:
    return await stancer.raw.request_json("GET", "/v2/checkout/", params={"limit": 10})
```

## Development

See [CONTRIBUTING.md](https://github.com/BiBzz/aiostancer/blob/development/CONTRIBUTING.md) and
[the architecture page](https://aiostancer.businessagile.eu/architecture/).

The source is on [GitHub](https://github.com/BiBzz/aiostancer), where
[issues](https://github.com/BiBzz/aiostancer/issues) and pull requests are welcome.

## Author

Created by [Alexandre BERREBI](https://businessagile.eu/en/about), maintained by
[Business Agile](https://businessagile.eu).

## License

MIT, see [LICENSE](https://github.com/BiBzz/aiostancer/blob/development/LICENSE). Stancer is a trademark of its owner, used here
only to name the API this library talks to.
