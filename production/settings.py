"""Process settings. Staging is an isolated rehearsal with pre-provisioned accounts."""

import os
import re
from ipaddress import ip_network
from pathlib import Path
from urllib.parse import urlsplit

from psycopg.conninfo import conninfo_to_dict
from psycopg.errors import ProgrammingError


def mode():
    return os.getenv("MEDLOOP_MODE", "")


def training():
    return mode() == "training"


def patient_access():
    return training() or os.getenv("PATIENT_ACCESS", "off") == "invitation"


def public_demo():
    return os.getenv("PUBLIC_DEMO", "0") == "1"


def channel_mode(channel):
    return os.getenv("DELIVERY_" + channel.upper(), "off")


def live_channel(channel):
    """Approved real provider delivery for one channel. Simulated sends stay training only."""
    return (
        mode() == "staging"
        and os.getenv("RESTRICTED_DEMO") != "1"
        and channel_mode(channel) == "approved"
        and os.getenv("EXTERNAL_COMMUNICATIONS") == "approved"
    )


def _bounded_days(name, default):
    value = os.getenv(name, default)
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 365:
        raise RuntimeError("Invalid " + name + " setting")


def trusted_proxies():
    configured = os.getenv("TRUSTED_PROXY_IPS", "").strip()
    for address in configured.split(",") if configured else ():
        try:
            ip_network(address.strip(), strict=False)
        except ValueError:
            raise RuntimeError(
                "TRUSTED_PROXY_IPS requires explicit IP addresses or networks"
            ) from None
    return configured


def validate():
    if os.getenv("PATIENT_ACCESS", "off") not in ("off", "invitation"):
        raise RuntimeError("Invalid PATIENT_ACCESS setting")
    if os.getenv("VIRTUAL_FINANCE", "0") not in ("0", "1"):
        raise RuntimeError("Invalid VIRTUAL_FINANCE setting")
    environment = mode()
    trusted_proxies()
    if environment not in ("training", "test", "staging", "production"):
        raise RuntimeError("Set MEDLOOP_MODE explicitly")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", os.getenv("DATABASE_SCHEMA", "public")):
        raise RuntimeError("Invalid DATABASE_SCHEMA setting")
    pool_min = os.getenv("DB_POOL_MIN", "1")
    pool_max = os.getenv("DB_POOL_MAX", "10")
    if not all(value.isascii() and value.isdigit() for value in (pool_min, pool_max)):
        raise RuntimeError("Invalid database connection pool bounds")
    if not 1 <= int(pool_min) <= int(pool_max) <= 20:
        raise RuntimeError("Invalid database connection pool bounds")
    if os.getenv("DATABASE_POOL_MODE", "session") not in ("session", "direct"):
        raise RuntimeError("Use direct or session pooling for durable workflow checkpoints")
    archive = os.getenv("DOCUMENT_ARCHIVE", "off")
    if archive not in ("off", "supabase"):
        raise RuntimeError("Invalid DOCUMENT_ARCHIVE setting")
    if archive == "supabase":
        if training():
            raise RuntimeError("External document archives are forbidden in training")
        if not re.fullmatch(r"https://[a-z0-9]{20}\.supabase\.co", os.getenv("SUPABASE_URL", "")):
            raise RuntimeError("Invalid private Supabase archive origin")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", os.getenv("SUPABASE_STORAGE_BUCKET", "")):
            raise RuntimeError("Invalid private archive bucket")
        secret_file = Path(os.getenv("SUPABASE_STORAGE_KEY_FILE", ""))
        if not secret_file.is_absolute() or not secret_file.is_file():
            raise RuntimeError("Private document archives require a managed backend secret")
    for name in ("REMINDER_DAYS", "FOLLOW_UP_DAYS"):
        _bounded_days(name, "5" if name == "REMINDER_DAYS" else "10")
    if os.getenv("MEDLOOP_FILE_LOGS", "0") not in ("0", "1"):
        raise RuntimeError("Invalid MEDLOOP_FILE_LOGS setting")
    for name in (
        "EXTERNAL_COMMUNICATIONS",
        "OPERATIONAL_ALERTS",
        "PAYMENT_TRANSACTIONS",
        "COURIER_TRACKING",
    ):
        flag = os.getenv(name, "off")
        if flag not in ("off", "approved"):
            raise RuntimeError("Invalid " + name + " setting")
        if flag == "approved" and training():
            raise RuntimeError(name + " is forbidden in training")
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
        port = os.getenv("SMTP_PORT", "465")
        if not port.isascii() or not port.isdigit() or not 1 <= int(port) <= 65535:
            raise RuntimeError("Invalid account email port")
    for ch in ("SMS", "WHATSAPP"):
        flag = os.getenv("DELIVERY_" + ch, "off")
        if flag == "simulate":
            if not training():
                raise RuntimeError("External parcel delivery is locked")
            if not Path(os.getenv("DELIVERY_PRIVATE_DIR", "")).is_absolute():
                raise RuntimeError("Missing private simulator storage")
        elif flag == "approved":
            # Live messaging needs an explicit external-communications approval and
            # managed provider credentials; training never permits real sends.
            if not live_channel(ch.lower()):
                raise RuntimeError("External parcel delivery is locked")
        elif flag != "off":
            raise RuntimeError("External parcel delivery is locked")
    if any(live_channel(ch) for ch in ("sms", "whatsapp")):
        from messaging import validate_configuration

        validate_configuration()
    if not training() and os.getenv("DELIVERY_PRIVATE_DIR"):
        raise RuntimeError("Private test transport forbidden")
    if os.getenv("PUBLIC_DEMO", "0") not in ("0", "1"):
        raise RuntimeError("Invalid PUBLIC_DEMO setting")
    if public_demo():
        if environment not in ("staging", "test"):
            raise RuntimeError("Public beta requires a separate managed database")
        for name in ("EXTERNAL_COMMUNICATIONS", "PAYMENT_TRANSACTIONS", "COURIER_TRACKING"):
            if os.getenv(name, "off") != "off":
                raise RuntimeError("Public beta requires payments and external services off")
        if os.getenv("VIRTUAL_FINANCE", "0") != "0":
            raise RuntimeError("Public beta requires payments off")
        if os.getenv("ACCOUNT_EMAIL", "off") != "off":
            raise RuntimeError("Public beta requires external messages off")
        for channel in ("SMS", "WHATSAPP"):
            if os.getenv("DELIVERY_" + channel, "off") != "off":
                raise RuntimeError("Public beta requires external messages off")
        if os.getenv("DOCUMENT_ARCHIVE", "off") != "off":
            raise RuntimeError("Public beta requires external storage off")
    for source in ("STAFF", "COURIER"):
        value = os.getenv("DELIVERY_" + source + "_FRESH_MINUTES", "15")
        if not value.isdigit() or not 1 <= int(value) <= 60:
            raise RuntimeError("Invalid observation freshness setting")
    if os.getenv("DATABASE_URL_FILE"):
        try:
            database_url = Path(os.environ["DATABASE_URL_FILE"]).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            raise RuntimeError("Managed database configuration is unreadable") from None
        os.environ["DATABASE_URL"] = database_url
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
        if (Path(__file__).resolve().parent / "dist/training").exists():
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
