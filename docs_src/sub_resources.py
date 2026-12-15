from aiostancer import Stancer


async def sub_resources(
    stancer: Stancer, customer_id: str, intent_id: str, mandate_id: str
) -> bytes:
    async for intent in stancer.customers(customer_id).payment_intents:
        print(intent.id, intent.status)
    async for refund in stancer.payment_intents(intent_id).refunds:
        print(refund.id, refund.amount)
    pdf: bytes = await stancer.mandates(mandate_id).download_pdf()
    return pdf
