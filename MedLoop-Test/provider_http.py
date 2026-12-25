"""Authenticated provider transport with explicit activation and fixed destinations."""

import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx


class ProviderResponse:
    def __init__(self, response):
        self.response = response

    def raise_for_status(self):
        code = self.response.status_code
        if code == 429:
            raise ConnectionRefusedError("Provider temporarily unavailable")
        if code >= 500:
            raise TimeoutError("Provider outcome requires reconciliation")
        if not 200 <= code < 300:
            raise ValueError("Provider refused submission")

    def json(self):
        try:
            return self.response.json()
        except ValueError:
            raise TimeoutError("Unknown provider outcome") from None


class ProviderTransport:
    def __init__(self, provider):
        if provider not in ("twilio", "razorpay", "shiprocket"):
            raise ValueError("Unknown provider")
        self.provider = provider

    def request(self, method, url, **kwargs):
        permissions = {
            "twilio": ("EXTERNAL_COMMUNICATIONS", "api.twilio.com"),
            "razorpay": ("PAYMENT_TRANSACTIONS", "api.razorpay.com"),
            "shiprocket": ("COURIER_TRACKING", "apiv2.shiprocket.in"),
        }
        flag, hostname = permissions[self.provider]
        if os.getenv(flag) != "approved":
            raise ValueError("Provider activation is required")
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != hostname
            or parsed.port not in (None, 443)
            or parsed.username
            or parsed.password
            or parsed.fragment
        ):
            raise ValueError("Unknown provider destination")
        if self.provider == "shiprocket" and method != "GET":
            raise ValueError("Courier transport supports tracking only")
        prefix = self.provider.upper()
        secret = Path(os.environ[prefix + "_SECRET_FILE"]).read_text().strip()
        if not secret:
            raise ValueError("Missing managed provider secret")
        kwargs.pop("timeout", None)
        credentials = {}
        if self.provider == "shiprocket":
            credentials["headers"] = {"Authorization": "Bearer " + secret}
        else:
            credentials["auth"] = (os.environ[prefix + "_USER"], secret)
        try:
            with httpx.Client(
                timeout=5,
                follow_redirects=False,
                trust_env=False,
                **credentials,
            ) as client:
                return ProviderResponse(client.request(method, url, **kwargs))
        except httpx.TimeoutException:
            raise TimeoutError("Unknown provider outcome") from None
        except httpx.RequestError:
            # A network break may follow acceptance. Reconcile before another POST.
            raise TimeoutError("Unknown provider outcome") from None

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)
