from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from enum import Enum
from http import HTTPStatus
from types import TracebackType
from typing import Any, Protocol, Self
from urllib.parse import quote

from httpx2 import (
    AsyncBaseTransport,
    AsyncClient,
    BasicAuth,
    ConnectError,
    ConnectTimeout,
    Response,
    TimeoutException,
    TransportError,
)
from pydantic import BaseModel
from stamina import retry_context
from whenever import Date, Instant

from aiostancer._errors import (
    StancerAPIError,
    StancerConfigurationError,
    StancerTimeoutError,
    StancerTransportError,
    api_error,
)
from aiostancer._settings import StancerSettings

IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})
RETRYABLE_STATUSES = frozenset(
    {
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.BAD_GATEWAY,
        HTTPStatus.SERVICE_UNAVAILABLE,
        HTTPStatus.GATEWAY_TIMEOUT,
    }
)
NEVER_PROCESSED_STATUSES = frozenset(
    {HTTPStatus.TOO_MANY_REQUESTS, HTTPStatus.SERVICE_UNAVAILABLE}
)
type QueryValue = str | int | float | bool | Enum | Instant | Date | None
type Query = Mapping[str, QueryValue | list[Any]]
type QueryPairs = list[tuple[str, str | int | float | bool | None]]


class Range(Protocol):
    """The `range` a Stancer list response carries."""

    @property
    def start(self) -> int: ...

    @property
    def limit(self) -> int: ...

    @property
    def has_more(self) -> bool: ...


def retry_decision(method: str, error: Exception) -> bool | float:
    """Tell stamina whether to retry, waiting Retry-After seconds when given."""
    if isinstance(error, StancerAPIError):
        if error.status_code not in RETRYABLE_STATUSES:
            return False
        if method not in IDEMPOTENT_METHODS and (
            error.status_code not in NEVER_PROCESSED_STATUSES
        ):
            return False
        retry_after = error.headers.get("retry-after", "")
        return float(retry_after) if retry_after.isdigit() else True
    if isinstance(error, StancerTransportError):
        return method in IDEMPOTENT_METHODS or isinstance(
            error.__cause__, ConnectError | ConnectTimeout
        )
    return False


def query_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, Instant | Date):
        return value.format_iso()
    return str(value)


def encode_query(params: Query | None) -> QueryPairs:
    pairs: QueryPairs = []
    for name, value in (params or {}).items():
        if value is None:
            continue
        values = value if isinstance(value, list) else [value]
        pairs.extend((name, query_value(item)) for item in values if item is not None)
    return pairs


def encode_body(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", by_alias=True, exclude_unset=True)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Instant | Date):
        return value.format_iso()
    if isinstance(value, dict):
        return {
            key: encode_body(item) for key, item in value.items() if item is not None
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [encode_body(item) for item in value]
    return value


class StancerClient:
    """Authenticated, retrying HTTP access to the Stancer API (`Stancer().raw`)."""

    def __init__(
        self,
        settings: StancerSettings | None = None,
        *,
        transport: AsyncBaseTransport | None = None,
        http_client: AsyncClient | None = None,
    ) -> None:
        self.settings = StancerSettings() if settings is None else settings
        self._owns_http_client = http_client is None
        self._http = http_client or AsyncClient(
            base_url=self.settings.api_url,
            transport=transport,
            timeout=self.settings.timeout,
        )

    @property
    def http_client(self) -> AsyncClient:
        return self._http

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_http_client:
            await self._http.aclose()

    @staticmethod
    def path(template: str, **values: Any) -> str:
        if any(value is None or value == "" for value in values.values()):
            missing = [name for name, value in values.items() if value in (None, "")]
            raise StancerConfigurationError(
                f"Empty path parameter: {', '.join(missing)}."
            )
        return template.format(
            **{
                name: quote(query_value(value), safe="")
                for name, value in values.items()
            }
        )

    def _auth(self) -> BasicAuth:
        if self.settings.secret_key is None:
            raise StancerConfigurationError(
                "No secret key given and none configured (STANCER_SECRET_KEY)."
            )
        # Stancer reads the secret key as the user name, with an empty password.
        return BasicAuth(self.settings.secret_key.get_secret_value(), "")

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = None,
        body: Any = None,
        headers: Mapping[str, str] | None = None,
    ) -> Response:
        """Send one request, retried on throttling and transient failures."""
        method = method.upper()
        query = encode_query(params)
        json_body = None if body is None else encode_body(body)
        request_headers = {"User-Agent": self.settings.user_agent, **(headers or {})}
        auth = self._auth()
        async for attempt in retry_context(
            on=lambda error: retry_decision(method, error),
            attempts=self.settings.retry_attempts,
            timeout=self.settings.retry_timeout,
            wait_initial=self.settings.retry_wait_initial,
            wait_max=self.settings.retry_wait_max,
        ):
            with attempt:
                return await self._send(
                    method, path, query, json_body, request_headers, auth
                )
        raise AssertionError("unreachable: stamina either returns or raises")

    async def _send(
        self,
        method: str,
        path: str,
        query: QueryPairs,
        json_body: Any,
        headers: dict[str, str],
        auth: BasicAuth,
    ) -> Response:
        try:
            response = await self._http.request(
                method,
                path,
                params=query,
                json=json_body,
                headers=headers,
                auth=auth,
            )
        except TimeoutException as error:
            raise StancerTimeoutError(method, path, repr(error)) from error
        except TransportError as error:
            raise StancerTransportError(method, path, repr(error)) from error
        if response.is_error:
            try:
                error_body: Any = response.json()
            except ValueError:
                error_body = response.text
            raise api_error(
                method,
                str(response.url),
                response.status_code,
                error_body,
                dict(response.headers),
            )
        return response

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        params: Query | None = None,
        body: Any = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        response = await self.request(
            method, path, params=params, body=body, headers=headers
        )
        if response.status_code == HTTPStatus.NO_CONTENT or not response.content:
            return None
        return response.json()


async def paginate[Item](
    fetch: Callable[[int], Awaitable[tuple[list[Item], Range]]],
) -> AsyncIterator[Item]:
    """Walk the `start` / `limit` pagination until the range says there is no more."""
    start = 0
    while True:
        items, page = await fetch(start)
        for item in items:
            yield item
        if not items or not page.has_more:
            return
        start = page.start + page.limit
