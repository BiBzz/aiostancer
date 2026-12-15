from aiostancer import Stancer
from aiostancer.types import Currency, PaymentIntentStatus


async def main(stancer: Stancer) -> None:
    async with stancer:
        intent = await stancer.payment_intents.create(
            amount=1999, currency=Currency.EUR, auto_capture=False
        )
        print(intent.url)  # send the customer there to pay

        intent = await stancer.payment_intents(intent.id)  # load
        if intent.status is PaymentIntentStatus.AUTHORIZED:
            await intent.capture()

        await stancer.payment_intents(intent.id).refund(amount=500)

        async for payment in stancer.payments.filter(order_id="order-42"):
            print(payment.id, payment.amount, payment.status)
