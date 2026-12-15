from aiostancer import Stancer
from aiostancer.types import Currency, PaymentIntentStatus


async def take_payment(stancer: Stancer) -> None:
    async with stancer:
        intent = await stancer.payment_intents.create(
            amount=1999, currency=Currency.EUR, auto_capture=False
        )
        print(intent.url)  # the payment page for your customer

        intent = await stancer.payment_intents(intent.id)
        if intent.status is PaymentIntentStatus.AUTHORIZED:
            await intent.capture()
