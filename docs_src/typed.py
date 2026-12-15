from aiostancer.resources import PaymentIntent
from aiostancer.types import Currency, PaymentIntentStatus, PaymentMethod


def card_payment_in_euros(intent: PaymentIntent) -> bool:
    return (
        intent.currency is Currency.EUR
        and intent.status is not PaymentIntentStatus.CANCELED
        and PaymentMethod.CARD in (intent.methods_allowed or [])
    )
