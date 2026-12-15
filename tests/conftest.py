import json
from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
import stamina
from httpx2 import MockTransport, Request, Response

from aiostancer import Stancer, StancerSettings
from aiostancer._client import StancerClient

type Handler = Callable[[Request], Response]


class Recorder:
    """A transport that answers from a queue of handlers and keeps every request."""

    def __init__(self) -> None:
        self.requests: list[Request] = []
        self.handlers: list[Handler] = []

    def reply(
        self,
        status: int = HTTPStatus.OK,
        body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        def handler(request: Request) -> Response:
            return Response(status, json=body, headers=headers)

        self.handlers.append(handler)

    def push(self, handler: Handler) -> None:
        self.handlers.append(handler)

    def __call__(self, request: Request) -> Response:
        self.requests.append(request)
        if not self.handlers:
            raise AssertionError(f"unexpected request {request.method} {request.url}")
        return self.handlers.pop(0)(request)

    def body(self, index: int = -1) -> Any:
        return json.loads(self.requests[index].content)


@pytest.fixture(autouse=True)
def no_retry_wait() -> Iterator[None]:
    stamina.set_testing(True, attempts=3)
    yield
    stamina.set_testing(False)


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


SETTINGS = StancerSettings(secret_key="stest_secret")


@pytest.fixture
def client(recorder: Recorder) -> StancerClient:
    return StancerClient(SETTINGS, transport=MockTransport(recorder))


@pytest.fixture
def stancer(recorder: Recorder) -> Stancer:
    return Stancer(settings=SETTINGS, transport=MockTransport(recorder))


def page(
    name: str, items: list[Any], *, start: int, has_more: bool, limit: int = 100
) -> dict[str, Any]:
    """A Stancer list response: the items and their `range`."""
    return {
        name: items,
        "range": {
            "start": start,
            "end": start + len(items),
            "limit": limit,
            "count": start + len(items) + (1 if has_more else 0),
            "has_more": has_more,
        },
    }
