import re
from http import HTTPStatus
from pathlib import Path

import pytest
from httpx2 import Request, Response

from aiostancer import Stancer
from docs_src import (
    client,
    errors,
    quickstart,
    raw,
    references,
    refund,
    sub_resources,
    take_payment,
    typed,
)
from tests.conftest import Recorder, page
from tests.test_objects import (
    CUSTOMER,
    CUSTOMER_ID,
    INTENT,
    INTENT_ID,
    PAYMENT,
    PAYMENT_ID,
    REFUND,
)

ROOT = Path(__file__).parent.parent.parent
PYTHON_BLOCK = re.compile(r"```python[^\n]*\n(.*?)```", re.S)
MANDATE_ID = "mdt_yWYfCSzsUUhr9KwMv7vuLZHX"
CREATED = {**INTENT, "status": "require_payment_method", "capture": False}
CAPTURED = {**INTENT, "status": "captured"}


def sent(recorder: Recorder) -> list[tuple[str, str]]:
    return [(request.method, request.url.path) for request in recorder.requests]


def test_readme_blocks_are_docs_src_lines() -> None:
    sources = [path.read_text() for path in (ROOT / "docs_src").glob("*.py")]
    blocks = PYTHON_BLOCK.findall((ROOT / "README.md").read_text())

    assert blocks
    for block in blocks:
        assert any(
            source.startswith(block) or f"\n{block}" in source for source in sources
        ), block


def test_doc_pages_include_docs_src() -> None:
    for path in (ROOT / "docs").glob("*.md"):
        for block in PYTHON_BLOCK.findall(path.read_text()):
            assert re.fullmatch(r'--8<-- "docs_src/\w+\.py"\n', block), path


async def test_quickstart(
    stancer: Stancer, recorder: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    recorder.reply(body=CREATED)
    recorder.reply(body=INTENT)
    recorder.reply(body=CAPTURED)
    recorder.reply(body=REFUND)
    recorder.reply(body=page("payments", [PAYMENT], start=0, has_more=False))

    await quickstart.main(stancer)

    assert sent(recorder) == [
        ("POST", "/v2/payment_intents/"),
        ("GET", f"/v2/payment_intents/{INTENT_ID}"),
        ("POST", f"/v2/payment_intents/{INTENT_ID}/capture"),
        ("POST", f"/v2/payment_intents/{INTENT_ID}/refund"),
        ("GET", "/v2/payments/"),
    ]
    assert recorder.body(0) == {"amount": 1999, "currency": "eur", "capture": False}
    assert recorder.body(3) == {"amount": 500}
    assert recorder.requests[4].url.params["order_id"] == "order-42"
    assert capsys.readouterr().out == (f"{INTENT['url']}\n{PAYMENT_ID} 1999 None\n")


async def test_client() -> None:
    stancer, live = client.connect()

    assert stancer.settings.secret_key is not None
    assert stancer.settings.secret_key.get_secret_value() == "stest_..."
    assert live.settings.secret_key is not None
    assert live.settings.secret_key.get_secret_value() == "sprod_..."
    assert live.raw.http_client is stancer.raw.http_client
    await stancer.aclose()


async def test_take_payment(
    stancer: Stancer, recorder: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    recorder.reply(body=CREATED)
    recorder.reply(body=INTENT)
    recorder.reply(body=CAPTURED)

    await take_payment.take_payment(stancer)

    assert sent(recorder) == [
        ("POST", "/v2/payment_intents/"),
        ("GET", f"/v2/payment_intents/{INTENT_ID}"),
        ("POST", f"/v2/payment_intents/{INTENT_ID}/capture"),
    ]
    assert recorder.body(0) == {"amount": 1999, "currency": "eur", "capture": False}
    assert capsys.readouterr().out == f"{INTENT['url']}\n"


async def test_refund_and_list(
    stancer: Stancer, recorder: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    recorder.reply(body=REFUND)
    recorder.reply(body=page("refunds", [REFUND], start=0, has_more=False))
    recorder.reply(body=page("payments", [PAYMENT], start=0, has_more=False))

    await refund.refund_and_list(stancer, INTENT_ID)

    assert sent(recorder) == [
        ("POST", f"/v2/payment_intents/{INTENT_ID}/refund"),
        ("GET", f"/v2/payment_intents/{INTENT_ID}/refunds"),
        ("GET", "/v2/payments/"),
    ]
    assert recorder.body(0) == {"amount": 500}
    assert recorder.requests[2].url.params["order_id"] == "order-42"
    assert capsys.readouterr().out == (
        f"{REFUND['id']} 500 to_refund\n{PAYMENT_ID} 1999\n"
    )


async def test_sub_resources(
    stancer: Stancer, recorder: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    recorder.reply(body=page("payment_intents", [INTENT], start=0, has_more=False))
    recorder.reply(body=page("refunds", [REFUND], start=0, has_more=False))

    def pdf(request: Request) -> Response:
        return Response(HTTPStatus.OK, content=b"%PDF-1.7")

    recorder.push(pdf)

    content = await sub_resources.sub_resources(
        stancer, CUSTOMER_ID, INTENT_ID, MANDATE_ID
    )

    assert content == b"%PDF-1.7"
    assert sent(recorder) == [
        ("GET", f"/v2/customers/{CUSTOMER_ID}/payment_intents"),
        ("GET", f"/v2/payment_intents/{INTENT_ID}/refunds"),
        ("GET", f"/v2/mandates/{MANDATE_ID}.pdf"),
    ]
    assert capsys.readouterr().out == (f"{INTENT_ID} authorized\n{REFUND['id']} 500\n")


async def test_references(stancer: Stancer, recorder: Recorder) -> None:
    recorder.reply(body={**CUSTOMER, "email": "a@example.com", "name": "Arthur"})
    recorder.reply(body=INTENT)

    intent = await references.charge_new_customer(stancer)

    assert intent.id == INTENT_ID
    assert sent(recorder) == [
        ("POST", "/v2/customers/"),
        ("POST", "/v2/payment_intents/"),
    ]
    assert recorder.body(0) == {"email": "a@example.com", "name": "Arthur"}
    assert recorder.body(1) == {"amount": 1999, "customer": CUSTOMER_ID}


async def test_typed(stancer: Stancer, recorder: Recorder) -> None:
    recorder.reply(body={**INTENT, "methods_allowed": ["card"]})

    intent = await stancer.payment_intents(INTENT_ID)

    assert typed.card_payment_in_euros(intent)


async def test_errors(
    stancer: Stancer, recorder: Recorder, capsys: pytest.CaptureFixture[str]
) -> None:
    recorder.reply(HTTPStatus.NOT_FOUND, {"error": "Not found"})
    recorder.reply(HTTPStatus.BAD_REQUEST, {"error": "Invalid key"})

    await errors.load(stancer, INTENT_ID)
    await errors.load(stancer, INTENT_ID)

    assert sent(recorder) == [("GET", f"/v2/payment_intents/{INTENT_ID}")] * 2
    assert capsys.readouterr().out == "400 Invalid key\n"


async def test_raw(stancer: Stancer, recorder: Recorder) -> None:
    body = page("payments", [PAYMENT], start=0, has_more=False, limit=10)
    recorder.reply(body=body)

    assert await raw.list_checkouts(stancer) == body
    assert sent(recorder) == [("GET", "/v2/checkout/")]
    assert recorder.requests[0].url.params["limit"] == "10"
