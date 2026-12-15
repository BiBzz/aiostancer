from aiostancer import NotFoundError, Stancer, StancerAPIError


async def load(stancer: Stancer, intent_id: str) -> None:
    try:
        await stancer.payment_intents(intent_id)
    except NotFoundError:
        ...
    except StancerAPIError as error:
        print(error.status_code, error.message)
