from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, PrivateAttr
from whenever import Instant


def _from_epoch(value: object) -> object:
    # The live API sends date-time fields as Unix timestamps, not the spec's ISO 8601.
    if isinstance(value, int) and not isinstance(value, bool):
        return Instant.from_timestamp(value)
    return value


type Timestamp = Annotated[Instant, BeforeValidator(_from_epoch)]


class StancerModel(BaseModel):
    """Base of every generated model: unknown fields are kept, not rejected."""

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,
        serialize_by_alias=True,
        use_enum_values=False,
        protected_namespaces=(),
    )

    _session: Any = PrivateAttr(default=None)
    _key: dict[str, str | None] = PrivateAttr(default_factory=dict)
