---
description: "Asynchronous, fully typed Python client for the Stancer payment API, with collections you iterate with async for and references you await."
---

<style>
.md-content .md-typeset h1 { display: none; }
</style>

# aiostancer

<p align="center">
  <a href="https://aiostancer.businessagile.eu"><img src="img/logo.svg" alt="aiostancer" width="430"></a>
</p>
<p align="center">
    <em>aiostancer, the Stancer payment API in Python, fully async and strongly typed.</em>
</p>
<p align="center">
<a href="https://github.com/BiBzz/aiostancer/blob/development/LICENSE" target="_blank"><img src="img/badges/license.svg" alt="License: MIT"></a>
<img src="img/badges/status.svg" alt="Status: beta">
<img src="img/badges/python.svg" alt="Python 3.12+">
</p>

---

**Documentation**: <a href="https://aiostancer.businessagile.eu" target="_blank">https://aiostancer.businessagile.eu</a>

**Source Code**: <a href="https://github.com/BiBzz/aiostancer" target="_blank">https://github.com/BiBzz/aiostancer</a>

**Created by**: <a href="https://businessagile.eu/en/about" target="_blank">Alexandre BERREBI</a>, maintained by <a href="https://businessagile.eu" target="_blank">Business Agile</a>

---

aiostancer is a client for the **Stancer payment API**, organised around what you manipulate (payment intents, payments, refunds, customers, payouts) rather than its URLs. It is **async from end to end**, **strongly typed**, and covers **every operation** of the v2 API.

aiostancer is an unofficial library: it is not affiliated with, endorsed by or supported by Stancer.

**aiostancer** is based on Python type annotations, and powered by <a href="https://docs.pydantic.dev" target="_blank">Pydantic</a>, <a href="https://pypi.org/project/httpx2/" target="_blank">httpx2</a>, <a href="https://whenever.readthedocs.io" target="_blank">whenever</a> and <a href="https://stamina.hynek.me" target="_blank">stamina</a>.

The key features are:

* **Async first**: one HTTP client per `Stancer` object, every call awaited. The official `stancer` package sends its requests with `requests` and blocks the event loop.
* **References and objects**: `stancer.payment_intents(intent_id)` acts without reading the intent first, `await` loads it, and a loaded intent is still a reference.
* **Collections**: `async for` reads every page, `filter()` narrows.
* **One method per action**: `intent.capture()`, `intent.refund(amount=500)`, `mandate.download_pdf()`.
* **Sub-collections**: `customer.payment_intents`, `payment_intent.refunds`, `payout.payments`.
* **Safe retries**: a payment is never sent twice; throttling and transient failures are retried when that is safe.
* **Complete**: generated from the OpenAPI file Stancer publishes, 78 operations, each reachable.

## Requirements

A recent and currently supported <a href="https://www.python.org/downloads/" target="_blank">version of Python</a>: 3.12 or later.

A Stancer secret key (`stest_...` or `sprod_...`), given as an argument or read from `STANCER_SECRET_KEY`.

## Installation

```console
$ pip install aiostancer
---> 100%
Successfully installed aiostancer httpx2 pydantic pydantic-settings stamina whenever
```

## Example

### Connect

```python
--8<-- "docs_src/client.py"
```

A value left out is read from `STANCER_SECRET_KEY` or `STANCER_API_URL`.

### Take a payment

```python hl_lines="7  12  14"
--8<-- "docs_src/take_payment.py"
```

`stancer.payment_intents(intent_id)` is a reference: it makes no request. `await` loads the intent, and an action runs directly on the reference. Amounts are integers in the currency's minor unit: `1999` is 19.99 euros.

### Refund, list

```python
--8<-- "docs_src/refund.py"
```

### Editor support everywhere

Arguments, fields and results are typed, and checked with `mypy --strict`. Dates are `whenever.Instant` and `whenever.Date`, enumerations are open so that a status Stancer adds later does not break your code.

## License

This project is licensed under the terms of the [MIT license](https://github.com/BiBzz/aiostancer/blob/development/LICENSE).
