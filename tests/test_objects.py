import json
import re
from http import HTTPStatus
from pathlib import Path

import pytest
from httpx2 import Response
from whenever import Instant
from yaml import safe_load

import aiostancer
from aiostancer import NotFoundError, Stancer
from aiostancer.resources import (
    Customer,
    CustomerRef,
    Payment,
    PaymentIntent,
    Refund,
    SepaCheckRef,
)
from aiostancer.types import (
    CustomerIn,
    Origin,
    PaymentIntentStatus,
    Subscription,
)
from tests.conftest import Recorder, page

ROOT = Path(__file__).parent.parent
CUSTOMER_ID = "cust_yWYfCSzsUUhr9KwMv7vuLZHX"
INTENT_ID = "pi_yWYfCSzsUUhr9KwMv7vuLZHX"
PAYMENT_ID = "paym_yWYfCSzsUUhr9KwMv7vuLZHX"
CUSTOMER = {
    "id": CUSTOMER_ID,
    "created": "2026-12-01T08:00:00Z",
    "name": "Arthur Martin",
    "deleted": False,
}
INTENT = {
    "id": INTENT_ID,
    "amount": 1999,
    "currency": "eur",
    "status": "authorized",
    "url": f"https://payment.stancer.com/{INTENT_ID}",
    "threeds": "auto",
    "created_at": "2026-12-01T08:00:00Z",
    "origin": 1,
    "customer": CUSTOMER_ID,
}
REFUND = {
    "id": "refd_yWYfCSzsUUhr9KwMv7vuLZHX",
    "amount": 500,
    "currency": "eur",
    "payment_intent": INTENT_ID,
    "payment": PAYMENT_ID,
    "created": "2026-12-02T08:00:00Z",
    "status": "to_refund",
}
PAYMENT = {
    "id": PAYMENT_ID,
    "amount": 1999,
    "currency": "eur",
    "created": "2026-12-01T08:00:00Z",
    "origin": 1,
}


def test_a_reference_makes_no_request(stancer: Stancer, recorder: Recorder) -> None:
    customer = stancer.customers(CUSTOMER_ID)

    assert isinstance(customer, CustomerRef)
    assert not isinstance(customer, Customer)
    assert CUSTOMER_ID in repr(customer) and "not loaded" in repr(customer)
    assert recorder.requests == []


async def test_awaiting_a_reference_loads_the_object(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=INTENT)

    intent = await stancer.payment_intents(INTENT_ID)

    assert isinstance(intent, PaymentIntent)
    assert intent.amount == 1999
    assert intent.status is PaymentIntentStatus.AUTHORIZED
    assert intent.created_at == Instant.from_utc(2026, 12, 1, 8)
    assert recorder.requests[0].method == "GET"
    assert recorder.requests[0].url.path == f"/v2/payment_intents/{INTENT_ID}"


async def test_an_action_runs_without_loading(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body={**INTENT, "status": "captured"})

    intent = await stancer.payment_intents(INTENT_ID).capture()

    (request,) = recorder.requests
    assert request.method == "POST"
    assert request.url.path == f"/v2/payment_intents/{INTENT_ID}/capture"
    assert isinstance(intent, PaymentIntent)
    assert intent.status is PaymentIntentStatus.CAPTURED


async def test_a_loaded_object_acts_on_itself(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=INTENT)
    recorder.reply(body=REFUND)

    intent = await stancer.payment_intents(INTENT_ID)
    refund = await intent.refund(amount=500)

    assert isinstance(refund, Refund)
    assert refund.amount == 500
    assert recorder.requests[1].url.path == f"/v2/payment_intents/{INTENT_ID}/refund"
    assert recorder.body() == {"amount": 500}


async def test_iterating_reads_every_page_and_yields_objects(
    stancer: Stancer, recorder: Recorder
) -> None:
    other = {**INTENT, "id": "pi_SEqIZS1c23dfKculquz8idzR"}
    recorder.reply(body=page("payment_intents", [INTENT], start=0, has_more=True))
    recorder.reply(body=page("payment_intents", [other], start=100, has_more=False))

    intents = stancer.payment_intents.filter(order_id="order-1")
    found = [intent async for intent in intents]

    assert [intent.id for intent in found] == [INTENT_ID, other["id"]]
    assert all(isinstance(intent, PaymentIntent) for intent in found)
    params = [request.url.params for request in recorder.requests]
    assert [p["start"] for p in params] == ["0", "100"]
    assert {p["limit"] for p in params} == {"100"}
    assert {p["order_id"] for p in params} == {"order-1"}


async def test_filters_add_up_and_leave_the_collection_unchanged(
    stancer: Stancer, recorder: Recorder
) -> None:
    customers = stancer.customers
    narrowed = customers.filter(email="a@b.c").filter(country="FR")
    recorder.reply(body=page("customers", [], start=0, has_more=False))

    assert await narrowed.all() == []
    params = recorder.requests[0].url.params
    assert (params["email"], params["country"]) == ("a@b.c", "FR")
    assert "email" not in repr(customers)


async def test_creating_returns_a_loaded_object_and_takes_references(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=INTENT)

    intent = await stancer.payment_intents.create(
        amount=1999, customer=stancer.customers(CUSTOMER_ID)
    )

    assert isinstance(intent, PaymentIntent)
    assert recorder.requests[0].url.path == "/v2/payment_intents/"
    assert recorder.body() == {"amount": 1999, "customer": CUSTOMER_ID}


async def test_a_renamed_field_keeps_its_name_as_an_argument(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body={**INTENT, "capture": False, "origin": 9})

    intent = await stancer.payment_intents.create(amount=1999, auto_capture=False)

    assert intent.auto_capture is False
    assert intent.origin == 9
    assert intent.origin is not Origin.VALUE_1
    assert recorder.body() == {"amount": 1999, "capture": False}


async def test_a_body_field_keeps_its_name_when_a_query_flag_shares_it(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(
        body={
            "id": "sepa_yWYfCSzsUUhr9KwMv7vuLZHX",
            "bic": "TESTFRPP",
            "created": "2026-12-01T08:00:00Z",
            "last4": "0189",
            "name": "Arthur Martin",
            "deleted": False,
        }
    )

    await stancer.sepa_accounts.create(
        name="Arthur Martin", iban="FR7630006000011234567890189", bic="TESTFRPP"
    )

    assert recorder.body()["bic"] == "TESTFRPP"
    assert "bic" not in recorder.requests[0].url.params


async def test_a_filter_takes_a_reference(stancer: Stancer, recorder: Recorder) -> None:
    recorder.reply(body=page("cards", [], start=0, has_more=False))

    await stancer.cards.filter(customer=stancer.customers(CUSTOMER_ID)).all()

    assert recorder.requests[0].url.params["customer"] == CUSTOMER_ID


async def test_a_sub_collection_lists_under_its_parent(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=page("refunds", [REFUND], start=0, has_more=False))

    refunds = await stancer.payment_intents(INTENT_ID).refunds.all()

    assert [refund.id for refund in refunds] == [REFUND["id"]]
    assert isinstance(refunds[0], Refund)
    assert recorder.requests[0].url.path == f"/v2/payment_intents/{INTENT_ID}/refunds"


async def test_a_sub_collection_without_pages_reads_one_list(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=[REFUND])

    refunds = await stancer.payments(PAYMENT_ID).refunds.all()

    assert isinstance(refunds[0], Refund)
    assert recorder.requests[0].url.path == f"/v2/payments/{PAYMENT_ID}/refunds"
    assert "start" not in recorder.requests[0].url.params


async def test_a_sub_collection_of_plain_models(
    stancer: Stancer, recorder: Recorder
) -> None:
    subscription = {
        "id": "sub_yWYfCSzsUUhr9KwMv7vuLZHX",
        "customer": CUSTOMER_ID,
        "items": {"plan": 1},
        "status": "active",
        "start_at": "2026-12-01",
    }
    recorder.reply(body=page("subscriptions", [subscription], start=0, has_more=False))

    subscriptions = await stancer.customers(CUSTOMER_ID).subscriptions.all()

    assert isinstance(subscriptions[0], Subscription)
    assert subscriptions[0].id == subscription["id"]


async def test_an_object_reached_from_a_payout_can_act(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=page("payments", [PAYMENT], start=0, has_more=False))
    recorder.reply(body=REFUND)

    (payment,) = await stancer.payouts("pout_x").payments.all()
    await payment.refund()

    assert isinstance(payment, Payment)
    assert recorder.requests[1].url.path == f"/v2/payments/{PAYMENT_ID}/refund"


async def test_the_mandate_pdf_is_bytes(stancer: Stancer, recorder: Recorder) -> None:
    recorder.push(lambda request: Response(HTTPStatus.OK, content=b"%PDF-1.7"))

    pdf = await stancer.mandates("mndt_x").download_pdf()

    assert pdf == b"%PDF-1.7"
    assert recorder.requests[0].url.path == "/v2/mandates/mndt_x.pdf"


async def test_a_creation_answering_an_identifier_gives_a_reference(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body={"id": "chck_yWYfCSzsUUhr9KwMv7vuLZHX"})

    check = await stancer.sepa_checks.create(iban="FR7630006000011234567890189")

    assert isinstance(check, SepaCheckRef)
    assert recorder.requests[0].url.path == "/v2/sepa/check/"
    assert "chck_yWYfCSzsUUhr9KwMv7vuLZHX" in repr(check)


async def test_a_collection_without_a_list_refuses_iteration(
    stancer: Stancer,
) -> None:
    with pytest.raises(TypeError, match="cannot be listed"):
        await stancer.sepa_checks.all()


async def test_ping(stancer: Stancer, recorder: Recorder) -> None:
    recorder.reply(body={})

    assert await stancer.ping() == {}
    assert recorder.requests[0].url.path == "/v2/ping"


async def test_deleting_a_webhook_returns_nothing(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.push(lambda request: Response(HTTPStatus.NO_CONTENT))

    await stancer.webhooks("we_x").delete()

    assert recorder.requests[0].method == "DELETE"


async def test_an_empty_identifier_is_refused(stancer: Stancer) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        stancer.customers("")


async def test_a_missing_object_raises_the_api_error(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(HTTPStatus.NOT_FOUND, {"error": "No such customer"})

    with pytest.raises(NotFoundError, match="No such customer"):
        await stancer.customers("cust_missing")


def test_with_options_shares_the_connections(stancer: Stancer) -> None:
    other = stancer.with_options(secret_key="sprod_other")

    assert other.settings.secret_key is not None
    assert other.settings.secret_key.get_secret_value() == "sprod_other"
    assert other.raw.http_client is stancer.raw.http_client


def test_no_public_name_carries_an_api_version() -> None:
    package = Path(aiostancer.__file__).parent
    versioned = re.compile(r"V\d+")
    for path in (package / "__init__.py", package / "types.py"):
        exported = re.findall(
            r"^    ['\"](\w+)['\"],$", path.read_text(encoding="utf-8"), re.M
        )
        assert exported
        assert not [name for name in exported if versioned.search(name)], path
    public = re.findall(r"^class (\w+)", (package / "resources.py").read_text(), re.M)
    assert not [name for name in public if versioned.search(name)]


def operation_ids() -> list[str]:
    spec = json.loads((ROOT / "specs" / "openapi.json").read_text(encoding="utf-8"))
    return [
        operation["operationId"]
        for item in spec["paths"].values()
        for verb, operation in item.items()
        if verb in ("get", "post", "put", "patch", "delete")
    ]


def test_every_operation_is_placed_exactly_once() -> None:
    coverage = (ROOT / "docs" / "coverage.md").read_text(encoding="utf-8")
    rows = [
        line.split(" | ") for line in coverage.splitlines() if line.startswith("| ")
    ]
    placed = [row[0].removeprefix("| ") for row in rows[1:]]

    assert sorted(placed) == sorted(operation_ids())
    assert len(placed) == len(set(placed))


def test_the_mapping_only_names_existing_operations() -> None:
    mapping = safe_load((ROOT / "mapping.yaml").read_text(encoding="utf-8"))
    known = set(operation_ids())

    for section in ("raw_only", "members"):
        assert set(mapping[section]) <= known, section
    assert set(mapping["raw_only"].values()) == {"deprecated"}


def test_deprecated_operations_stay_out_of_the_object_layer() -> None:
    spec = json.loads((ROOT / "specs" / "openapi.json").read_text(encoding="utf-8"))
    mapping = safe_load((ROOT / "mapping.yaml").read_text(encoding="utf-8"))
    deprecated = {
        operation["operationId"]
        for item in spec["paths"].values()
        for operation in item.values()
        if isinstance(operation, dict) and operation.get("deprecated")
    }

    assert deprecated == set(mapping["raw_only"])


async def test_an_argument_taking_an_object_or_its_identifier_takes_a_reference(
    stancer: Stancer, recorder: Recorder
) -> None:
    recorder.reply(body=CUSTOMER)
    recorder.reply(body=PAYMENT)
    recorder.reply(body=PAYMENT)

    customer = await stancer.customers(CUSTOMER_ID)
    await stancer.payments.create(amount=1999, customer=customer)
    await stancer.payments.create(amount=1999, customer=CustomerIn(name="Arthur"))

    assert recorder.body(1) == {"amount": 1999, "customer": CUSTOMER_ID}
    assert recorder.body(2) == {"amount": 1999, "customer": {"name": "Arthur"}}
