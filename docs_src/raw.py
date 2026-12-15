from typing import Any

from aiostancer import Stancer


async def list_checkouts(stancer: Stancer) -> Any:
    return await stancer.raw.request_json("GET", "/v2/checkout/", params={"limit": 10})
