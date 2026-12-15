from base64 import b64encode
from http import HTTPStatus

import pytest
from httpx2 import ConnectError, MockTransport, ReadTimeout, Request, Response
from whenever import Instant

from aiostancer import (
    BadRequestError,
    GoneError,
    InvalidRequestError,
    NotFoundError,
    ServerError,
    StancerAPIError,
    StancerConfigurationError,
    StancerSettings,
    StancerTimeoutError,
    StancerTransportError,
    TooManyRequestsError,
    UnauthorizedError,
)
from aiostancer._client import StancerClient
from aiostancer.types import PaymentIntentStatus
from tests.conftest import SETTINGS, Recorder


async def test_requests_carry_the_secret_key_as_basic_auth(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.reply(body={})

    await client.request("GET", "/v2/ping")

    expected = b64encode(b"stest_secret:").decode()
    assert recorder.requests[0].headers["Authorization"] == f"Basic {expected}"
    assert recorder.requests[0].headers["User-Agent"] == "aiostancer"
    assert str(recorder.requests[0].url) == "https://api.stancer.com/v2/ping"


async def test_a_missing_secret_key_is_a_configuration_error(
    recorder: Recorder,
) -> None:
    client = StancerClient(StancerSettings(), transport=MockTransport(recorder))

    with pytest.raises(StancerConfigurationError, match="STANCER_SECRET_KEY"):
        await client.request("GET", "/v2/ping")
    assert recorder.requests == []


async def test_query_values_are_encoded_and_none_dropped(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.reply(body={})

    await client.request(
        "GET",
        "/x",
        params={
            "flag": True,
            "status": PaymentIntentStatus.CAPTURED,
            "created": Instant.from_utc(2026, 12, 1),
            "name": None,
        },
    )

    assert dict(recorder.requests[0].url.params) == {
        "flag": "true",
        "status": "captured",
        "created": "2026-12-01T00:00:00Z",
    }


def test_path_parameters_are_quoted() -> None:
    assert StancerClient.path("/a/{id}", id="x/y z") == "/a/x%2Fy%20z"


def test_an_empty_path_parameter_is_refused() -> None:
    with pytest.raises(StancerConfigurationError):
        StancerClient.path("/a/{id}", id="")


def test_settings_read_the_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STANCER_SECRET_KEY", "sprod_from_env")
    monkeypatch.setenv("STANCER_API_URL", "https://api.example.test")

    settings = StancerSettings()

    assert settings.secret_key is not None
    assert settings.secret_key.get_secret_value() == "sprod_from_env"
    assert settings.api_url == "https://api.example.test"


@pytest.mark.parametrize(
    ("status", "body", "error", "message"),
    [
        (HTTPStatus.NOT_FOUND, {"error": "No such customer"}, NotFoundError, None),
        (HTTPStatus.UNAUTHORIZED, {"error": "Bad key"}, UnauthorizedError, None),
        (HTTPStatus.BAD_REQUEST, {"error": {"message": "bad"}}, BadRequestError, "bad"),
        (HTTPStatus.GONE, {"error": "Check expired"}, GoneError, None),
        (HTTPStatus.INTERNAL_SERVER_ERROR, "oops", ServerError, "oops"),
        (HTTPStatus.IM_A_TEAPOT, {"error": "tea"}, StancerAPIError, "tea"),
    ],
)
async def test_errors_are_typed(
    client: StancerClient,
    recorder: Recorder,
    status: HTTPStatus,
    body: object,
    error: type[StancerAPIError],
    message: str | None,
) -> None:
    recorder.reply(status, body)

    with pytest.raises(error) as caught:
        await client.request("GET", "/x")

    assert caught.value.status_code == status
    if message is not None:
        assert caught.value.message == message


async def test_a_validation_error_lists_what_is_wrong(
    client: StancerClient, recorder: Recorder
) -> None:
    detail = [{"loc": ["body", "amount"], "msg": "field required", "type": "missing"}]
    recorder.reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"detail": detail})

    with pytest.raises(InvalidRequestError) as caught:
        await client.request("POST", "/v2/payment_intents/", body={})

    assert caught.value.message == "body.amount: field required"
    assert caught.value.errors == detail


async def test_throttling_is_retried(client: StancerClient, recorder: Recorder) -> None:
    recorder.reply(HTTPStatus.TOO_MANY_REQUESTS, {}, headers={"Retry-After": "1"})
    recorder.reply(body={"ok": True})

    assert await client.request_json("POST", "/x", body={}) == {"ok": True}
    assert len(recorder.requests) == 2


async def test_retries_stop_after_the_last_attempt(
    client: StancerClient, recorder: Recorder
) -> None:
    for _ in range(3):
        recorder.reply(HTTPStatus.TOO_MANY_REQUESTS, {})

    with pytest.raises(TooManyRequestsError):
        await client.request("GET", "/x")
    assert len(recorder.requests) == 3


async def test_a_post_is_not_retried_on_a_bad_gateway(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.reply(HTTPStatus.BAD_GATEWAY, {})

    with pytest.raises(ServerError):
        await client.request("POST", "/x", body={})
    assert len(recorder.requests) == 1


async def test_a_get_is_retried_on_a_bad_gateway(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.reply(HTTPStatus.BAD_GATEWAY, {})
    recorder.reply(body={})

    await client.request("GET", "/x")

    assert len(recorder.requests) == 2


async def test_a_timeout_is_its_own_error_and_retried_when_safe(
    client: StancerClient, recorder: Recorder
) -> None:
    def slow(request: Request) -> Response:
        raise ReadTimeout("slow", request=request)

    for _ in range(3):
        recorder.push(slow)

    with pytest.raises(StancerTimeoutError) as caught:
        await client.request("GET", "/x")
    assert isinstance(caught.value, StancerTransportError)
    assert len(recorder.requests) == 3


async def test_a_post_is_not_retried_after_a_timeout(
    client: StancerClient, recorder: Recorder
) -> None:
    def slow(request: Request) -> Response:
        raise ReadTimeout("slow", request=request)

    recorder.push(slow)

    with pytest.raises(StancerTimeoutError):
        await client.request("POST", "/v2/payment_intents/", body={"amount": 100})
    assert len(recorder.requests) == 1


async def test_a_post_is_retried_when_the_connection_never_opened(
    recorder: Recorder,
) -> None:
    def refused(request: Request) -> Response:
        raise ConnectError("refused", request=request)

    recorder.push(refused)
    recorder.reply(body={})
    client = StancerClient(SETTINGS, transport=MockTransport(recorder))

    await client.request("POST", "/x", body={})

    assert len(recorder.requests) == 2


async def test_no_content_decodes_to_none(
    client: StancerClient, recorder: Recorder
) -> None:
    recorder.push(lambda request: Response(HTTPStatus.NO_CONTENT))

    assert await client.request_json("DELETE", "/x") is None


def test_unknown_enum_values_are_accepted() -> None:
    status = PaymentIntentStatus("on_hold")

    assert status == "on_hold"
    assert status.name == "ON_HOLD"
    assert PaymentIntentStatus("captured") is PaymentIntentStatus.CAPTURED
