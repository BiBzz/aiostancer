from aiostancer import Stancer
from aiostancer.resources import PaymentIntent


async def charge_new_customer(stancer: Stancer) -> PaymentIntent:
    customer = await stancer.customers.create(email="a@example.com", name="Arthur")
    intent = await stancer.payment_intents.create(amount=1999, customer=customer)
    return intent
