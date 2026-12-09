from fastapi import Request

# Reserved for local approval testing. This ID must never receive a payment.
SAMPLE_LINKED_ACCOUNT_ID = "acc_Example123456"


def is_local_request(request: Request) -> bool:
    loopback = {"localhost", "127.0.0.1", "::1"}
    return bool(request.client and request.client.host in loopback and request.url.hostname in loopback)
