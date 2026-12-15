# Changelog

Notable changes to this project, newest first.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-15

First version published on PyPI.

### Added

- `Stancer`, the client, with the secret key read from `STANCER_SECRET_KEY`
  and sent as HTTP Basic authentication, and `with_options()` to change
  settings while sharing connections.
- The 78 operations of the Stancer v2 API, generated from its OpenAPI file:
  `payment_intents`, `payments`, `refunds`, `disputes`, `payouts`,
  `customers`, `cards`, `sepa_accounts`, `mandates`, `sepa_checks`,
  `addresses`, `disbursements` and `webhooks` on the client, and
  `stancer.ping()`.
- Collections iterated with `async for`, every page read, narrowed with
  `filter()`; references that act without loading and load when awaited;
  loaded objects that are references too.
- Actions as methods (`capture()`, `refund()`, `download_pdf()`) and
  sub-collections under their parent (`customer.payment_intents`,
  `payment_intent.refunds`, `payout.payments`).
- Typed errors under `StancerAPIError`, `StancerTimeoutError`, retries with
  `stamina`, dates as `whenever.Instant` and `whenever.Date`, amounts as
  integers in minor units, open enumerations.
- `stancer.raw`, the underlying HTTP client, for the deprecated routes and
  anything else.
- Type information shipped with the package (`py.typed`).

[Unreleased]: https://github.com/BiBzz/aiostancer/compare/v0.1.0...development
[0.1.0]: https://github.com/BiBzz/aiostancer/releases/tag/v0.1.0
