from payment import PaymentGateway as Gateway

def submit(amount: int) -> int:
    gateway = Gateway()
    return gateway.charge(amount)
