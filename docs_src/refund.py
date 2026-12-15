from aiostancer import Stancer


async def refund_and_list(stancer: Stancer, intent_id: str) -> None:
    await stancer.payment_intents(intent_id).refund(amount=500)

    async for refund in stancer.payment_intents(intent_id).refunds:
        print(refund.id, refund.amount, refund.status)

    async for payment in stancer.payments.filter(order_id="order-42"):
        print(payment.id, payment.amount)
