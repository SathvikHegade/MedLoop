"""Process settings. Staging is an isolated rehearsal with pre-provisioned accounts."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from psycopg.conninfo import conninfo_to_dict
from psycopg.errors import ProgrammingError


def mode():
    return os.getenv("MEDLOOP_MODE", "")


def training():
    return mode() == "training"


def validate():
    environment = mode()
    email = os.getenv("ACCOUNT_EMAIL", "off")
    if email not in ("off", "smtp"):
        raise RuntimeError("Unknown account email provider")
    if email == "smtp":
        required = ("SMTP_HOST", "SMTP_USER", "SMTP_FROM", "SMTP_PASSWORD_FILE", "ACCOUNT_MAIL_DIR")
        if training() or os.getenv("EXTERNAL_COMMUNICATIONS") != "approved":
            raise RuntimeError("Account email requires an approved external provider")
        if any(not os.getenv(name) for name in required):
            raise RuntimeError("Missing managed account email settings")
        if not Path(os.environ["SMTP_PASSWORD_FILE"]).is_file():
            raise RuntimeError("Missing managed email secret")
        if not Path(os.environ["ACCOUNT_MAIL_DIR"]).is_absolute():
            raise RuntimeError("Account mail requires an absolute private directory")
        if "\n" in os.environ["SMTP_FROM"] or "\r" in os.environ["SMTP_FROM"]:
            raise RuntimeError("Invalid account email sender")
        if not os.getenv("SMTP_PORT", "465").isdigit():
            raise RuntimeError("Invalid account email port")
    for ch in ("SMS", "WHATSAPP"):
        flag = os.getenv("DELIVERY_" + ch, "off")
        if flag not in ("simulate", "off") or (flag == "simulate" and not training()):
            raise RuntimeError("External parcel delivery is locked")
        if flag == "simulate" and not Path(os.getenv("DELIVERY_PRIVATE_DIR", "")).is_absolute():
            raise RuntimeError("Missing private simulator storage")
    if not training() and os.getenv("DELIVERY_PRIVATE_DIR"):
        raise RuntimeError("Private test transport forbidden")
    for source in ("STAFF", "COURIER"):
        value = os.getenv("DELIVERY_" + source + "_FRESH_MINUTES", "15")
        if not value.isdigit() or not 1 <= int(value) <= 60:
            raise RuntimeError("Invalid observation freshness setting")
    if environment not in ("training", "test", "staging", "production"):
        raise RuntimeError("Set MEDLOOP_MODE explicitly")
    if os.getenv("DATABASE_URL_FILE"):
        os.environ["DATABASE_URL"] = Path(os.environ["DATABASE_URL_FILE"]).read_text().strip()
    if not os.getenv("DATABASE_URL"):
        raise RuntimeError("Database configuration is required")
    if not training() and any(
        os.getenv(k)
        for k in (
            "DEMO_SECRET",
            "TEST_CALLBACK",
            "TEST_PAYMENT_SECRET",
            "LOCAL_HTTP",
            "SIMULATOR",
            "DEMO_CLOCK",
            "ACCOUNT_INBOX",
            "ACCOUNT_ORIGIN",
        )
    ):
        raise RuntimeError("Training settings are forbidden")
    if environment in ("staging", "production"):
        url = urlsplit(os.getenv("PUBLIC_ORIGIN", ""))
        if (
            url.scheme != "https"
            or not url.hostname
            or url.hostname in ("localhost", "127.0.0.1")
            or url.path
            or url.username
            or url.query
            or url.fragment
        ):
            raise RuntimeError("A secure public origin is required")
        if not os.getenv("DATABASE_URL_FILE") or not os.getenv("SESSION_COOKIE", "").startswith(
            "__Host-"
        ):
            raise RuntimeError("Use managed secrets and a host-only cookie")
        if Path("dist/training").exists():
            raise RuntimeError("Training assets forbidden")
        try:
            database = conninfo_to_dict(os.environ["DATABASE_URL"])
        except (ValueError, ProgrammingError):
            raise RuntimeError("Invalid managed database configuration") from None
        if (
            database.get("sslmode") != "verify-full"
            or not database.get("host")
            or not database.get("sslrootcert")
        ):
            raise RuntimeError("Managed PostgreSQL requires certificate and hostname verification")
    if environment == "production":
        raise RuntimeError("Production release locked pending provider and clinical review")
