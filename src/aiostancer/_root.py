from types import TracebackType
from typing import Any, Self

from httpx2 import AsyncBaseTransport, AsyncClient
from pydantic import SecretStr

from aiostancer._client import StancerClient
from aiostancer._objects import Session
from aiostancer._settings import StancerSettings
from aiostancer.resources import StancerCollections


class Stancer(StancerCollections):
    """The Stancer API, one attribute per collection: `stancer.payment_intents`.

    Values left out are read from the `STANCER_*` environment variables.
    """

    def __init__(
        self,
        *,
        secret_key: str | None = None,
        api_url: str | None = None,
        settings: StancerSettings | None = None,
        http_client: AsyncClient | None = None,
        transport: AsyncBaseTransport | None = None,
    ) -> None:
        changes: dict[str, Any] = {
            "secret_key": None if secret_key is None else SecretStr(secret_key),
            "api_url": api_url,
        }
        base = StancerSettings() if settings is None else settings
        self.settings = base.model_copy(
            update={name: value for name, value in changes.items() if value is not None}
        )
        self.raw = StancerClient(
            self.settings, http_client=http_client, transport=transport
        )
        self._session = Session(self.raw)

    def with_options(self, **changes: Any) -> Self:
        """A client sharing this one's connections, with other settings."""
        if isinstance(changes.get("secret_key"), str):
            changes["secret_key"] = SecretStr(changes["secret_key"])
        settings = self.settings.model_copy(update=changes)
        return type(self)(settings=settings, http_client=self.raw.http_client)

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
        await self.raw.aclose()
