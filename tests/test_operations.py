import importlib
import inspect
from http import HTTPStatus

import pytest
from httpx2 import Response
from pydantic import BaseModel
from whenever import Date, Instant

from aiostancer._client import StancerClient
from aiostancer._operations.v2 import (
    Currency,
    CustomerOut,
    Origin,
    PaymentIntentOut,
    PaymentIntentStatus,
    StancerV2API,
)
from tests.conftest import Recorder, page

GENERATED_MODULES = ["aiostancer._operations.v2.models", "aiostancer.resources"]
CUSTOMER_ID = "cust_yWYfCSzsUUhr9KwMv7vuLZHX"
CUSTOMER = {
    "id": CUSTOMER_ID,
    "created": "2026-12-01T08:00:00Z",
    "date_birth": "1950-05-04",
    "deleted": False,
}


@pytest.mark.parametrize("module_name", GENERATED_MODULES)
def test_every_model_resolves_its_references(module_name: str) -> None:
    module = importlib.import_module(module_name)
    models = [
        value
        for value in vars(module).values()
        if inspect.isclass(value)
        and issubclass(value, BaseModel)
        and value.__module__ == module_name
    ]

    assert models
    for model in models:
        assert model.model_rebuild(raise_errors=True) in (None, True)


async def test_a_call_maps_arguments_and_parses_the_response(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.reply(
        body={
            "id": "pi_yWYfCSzsUUhr9KwMv7vuLZHX",
            "amount": 1999,
            "currency": "eur",
            "status": "require_payment_method",
            "url": "https://payment.stancer.com/pi_yWYfCSzsUUhr9KwMv7vuLZHX",
            "threeds": "auto",
            "created_at": "2026-12-01T08:00:00Z",
            "origin": 1,
            "capture": False,
        }
    )

    result = await StancerV2API(client).create_payment_intent(
        amount=1999, currency=Currency.EUR, capture=False
    )

    assert isinstance(result, PaymentIntentOut)
    assert result.status is PaymentIntentStatus.REQUIRE_PAYMENT_METHOD
    assert result.created_at == Instant.from_utc(2026, 12, 1, 8)
    assert result.auto_capture is False
    assert result.origin is Origin.VALUE_1
    assert recorder.requests[0].method == "POST"
    assert recorder.requests[0].url.path == "/v2/payment_intents/"
    assert recorder.body() == {"amount": 1999, "currency": "eur", "capture": False}


async def test_civil_dates_are_whenever_dates(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.reply(body=CUSTOMER)

    customer = await StancerV2API(client).get_customer(id=CUSTOMER_ID)

    assert isinstance(customer, CustomerOut)
    assert customer.date_birth == Date(1950, 5, 4)
    assert recorder.requests[0].url.path == f"/v2/customers/{CUSTOMER_ID}"


async def test_pagination_reads_every_page(
    client: StancerClient, recorder: Recorder
) -> None:
    second = {**CUSTOMER, "id": "cust_SEqIZS1c23dfKculquz8idzR"}
    recorder.reply(body=page("customers", [CUSTOMER], start=0, has_more=True, limit=1))
    recorder.reply(body=page("customers", [second], start=1, has_more=False, limit=1))

    customers = await StancerV2API(client).list_customers_all(email="a@b.c", limit=1)

    assert [c.id for c in customers] == [CUSTOMER["id"], second["id"]]
    params = [request.url.params for request in recorder.requests]
    assert [p["start"] for p in params] == ["0", "1"]
    assert {p["limit"] for p in params} == {"1"}
    assert {p["email"] for p in params} == {"a@b.c"}


async def test_a_file_is_returned_as_bytes(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.push(lambda request: Response(HTTPStatus.OK, content=b"%PDF"))

    pdf = await StancerV2API(client).get_mandate_pdf(id="mndt_x")

    assert pdf == b"%PDF"
    assert recorder.requests[0].url.path == "/v2/mandates/mndt_x.pdf"


def test_a_deprecated_twin_keeps_the_long_name() -> None:
    api = StancerV2API
    assert api.list_payments.__doc__ is not None
    assert "Deprecated" not in api.list_payments.__doc__
    assert "Deprecated" in (api.list_payments_v2_checkout_get.__doc__ or "")
