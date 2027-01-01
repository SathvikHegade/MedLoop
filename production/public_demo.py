"""Public beta mode: fixed shared test accounts, only while PUBLIC_DEMO=1.

These credentials are deliberately public and reusable. They are shown in the
beta bar so a visitor can sign in to the shared clinic, pharmacy and delivery
accounts, plus the sample patient code. Nothing here applies unless
PUBLIC_DEMO=1; the normal login path is unchanged otherwise.
"""

import hmac
import os

TENANT = "Indiranagar"
PHARMACY = "Indiranagar Pharmacy"
PATIENT_NAME = "Meera Rao"
PATIENT_CODE = "PatientBeta2027!"

ACCOUNTS = (
    {
        "role": "clinic",
        "label": "Clinic",
        "login": "clinic",
        "password": "ClinicBeta2027!",
        "code": "246810",
    },
    {
        "role": "pharmacy",
        "label": "Pharmacy",
        "login": "pharmacy",
        "password": "PharmacyBeta2027!",
        "code": "135790",
    },
    {
        "role": "ops",
        "label": "Delivery",
        "login": "delivery",
        "password": "DeliveryBeta2027!",
        "code": "864209",
    },
)

# Account management and administrator endpoints stay closed in the public beta.
BLOCKED_PREFIXES = (
    "/api/accounts/",
    "/api/registration",
    "/api/organisation/",
    "/api/control/enrol",
    "/api/control/overview",
    "/api/control/proof",
    "/api/control/decision",
    "/api/control/ticket",
    "/api/control/member",
    "/api/control/partner",
    "/api/control/resolve/",
)


def enabled():
    return os.getenv("PUBLIC_DEMO", "0") == "1"


def same(left, right):
    return hmac.compare_digest(left.encode("utf8"), right.encode("utf8"))


def credentials():
    """Sign-in details shown in the beta bar. Served only while PUBLIC_DEMO=1."""
    return {
        "staff": [
            {
                "role": account["role"],
                "label": account["label"],
                "login": account["login"],
                "password": account["password"],
                "code": account["code"],
            }
            for account in ACCOUNTS
        ],
        "patient": {"label": "Sample patient", "code": PATIENT_CODE},
    }


def staff(login, secret, factor):
    for account in ACCOUNTS:
        if same(account["login"], login):
            if same(account["password"], secret) and same(account["code"], factor):
                return account
            return None
    return None


def patient(code):
    return same(PATIENT_CODE, code)


def blocked(path):
    if path.startswith(BLOCKED_PREFIXES):
        return True
    return path.startswith("/api/partners") and not path.startswith("/api/partners/returns")
