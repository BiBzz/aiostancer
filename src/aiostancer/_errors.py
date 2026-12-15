from http import HTTPStatus
from typing import Any


class StancerError(Exception):
    """Base class of every error raised by aiostancer."""


class StancerConfigurationError(StancerError):
    """A value the request needs is neither given nor configured."""


class StancerTransportError(StancerError):
    """The API could not be reached, or the connection broke."""

    def __init__(self, method: str, url: str, reason: str) -> None:
        super().__init__(f"{method} {url} failed: {reason}")
        self.method = method
        self.url = url


class StancerTimeoutError(StancerTransportError):
    """The API did not answer in time."""


class StancerAPIError(StancerError):
    """The API answered with an error status."""

    def __init__(
        self,
        method: str,
        url: str,
        status_code: int,
        body: Any,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.method = method
        self.url = url
        self.status_code = status_code
        self.body = body
        self.headers = headers or {}
        self.message: str = error_message(body)
        super().__init__(f"{method} {url} answered {status_code}: {self.message}")


class BadRequestError(StancerAPIError):
    pass


class UnauthorizedError(StancerAPIError):
    pass


class PaymentRequiredError(StancerAPIError):
    pass


class ForbiddenError(StancerAPIError):
    pass


class NotFoundError(StancerAPIError):
    pass


class ConflictError(StancerAPIError):
    pass


class GoneError(StancerAPIError):
    pass


class InvalidRequestError(StancerAPIError):
    """The request failed validation (`HTTPValidationError` of the spec)."""

    @property
    def errors(self) -> list[dict[str, Any]]:
        """Each `ValidationError` of the body: `loc`, `msg` and `type`."""
        detail = self.body.get("detail") if isinstance(self.body, dict) else None
        return (
            [item for item in detail if isinstance(item, dict)]
            if isinstance(detail, list)
            else []
        )


class TooManyRequestsError(StancerAPIError):
    pass


class ServerError(StancerAPIError):
    pass


ERRORS_BY_STATUS: dict[int, type[StancerAPIError]] = {
    HTTPStatus.BAD_REQUEST: BadRequestError,
    HTTPStatus.UNAUTHORIZED: UnauthorizedError,
    HTTPStatus.PAYMENT_REQUIRED: PaymentRequiredError,
    HTTPStatus.FORBIDDEN: ForbiddenError,
    HTTPStatus.NOT_FOUND: NotFoundError,
    HTTPStatus.CONFLICT: ConflictError,
    HTTPStatus.GONE: GoneError,
    HTTPStatus.UNPROCESSABLE_ENTITY: InvalidRequestError,
    HTTPStatus.TOO_MANY_REQUESTS: TooManyRequestsError,
}


def error_message(body: Any) -> str:
    """The `error` of `BaseHTTPException`, or the `detail` of `HTTPValidationError`."""
    if not isinstance(body, dict):
        return str(body or "")
    error = body.get("error")
    if isinstance(error, dict):
        error = error.get("message")
    if error:
        return str(error)
    detail = body.get("detail")
    if isinstance(detail, list):
        return "; ".join(
            f"{'.'.join(str(part) for part in item.get('loc', []))}: {item.get('msg')}"
            if isinstance(item, dict)
            else str(item)
            for item in detail
        )
    return str(detail or body.get("message") or body)


def api_error(
    method: str,
    url: str,
    status_code: int,
    body: Any,
    headers: dict[str, str] | None = None,
) -> StancerAPIError:
    error_class = ERRORS_BY_STATUS.get(
        status_code,
        ServerError
        if status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        else StancerAPIError,
    )
    return error_class(method, url, status_code, body, headers)
