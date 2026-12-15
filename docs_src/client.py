from aiostancer import Stancer


def connect() -> tuple[Stancer, Stancer]:
    stancer = Stancer(secret_key="stest_...")
    live = stancer.with_options(secret_key="sprod_...")  # same connections
    return stancer, live
