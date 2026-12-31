import os

import pytest

from settings import validate


@pytest.fixture
def environment(monkeypatch):
    for name in list(os.environ):
        if name.startswith(("MEDLOOP_", "ACCOUNT_", "SMTP_", "DELIVERY_", "TWILIO_", "CONTACT_KEY_")) or name in {
            "DATABASE_URL",
            "DATABASE_URL_FILE",
            "PUBLIC_ORIGIN",
            "SESSION_COOKIE",
            "EXTERNAL_COMMUNICATIONS",
            "OPERATIONAL_ALERTS",
            "PAYMENT_TRANSACTIONS",
            "COURIER_TRACKING",
            "REMINDER_DAYS",
            "FOLLOW_UP_DAYS",
            "DEMO_SECRET",
            "TEST_CALLBACK",
            "TEST_PAYMENT_SECRET",
            "LOCAL_HTTP",
            "SIMULATOR",
            "DEMO_CLOCK",
            "ALERT_WEBHOOK_URL_FILE",
        }:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MEDLOOP_MODE", "test")
    monkeypatch.setenv("DATABASE_URL", "postgresql://test")
    return monkeypatch


def test_default_configuration_is_valid(environment):
    validate()


@pytest.mark.parametrize("name", ["REMINDER_DAYS", "FOLLOW_UP_DAYS"])
@pytest.mark.parametrize("value", ["", "0", "-1", "366", "abc", " 5", "5.0", "١"])
def test_days_are_bounded_whole_numbers(environment, name, value):
    environment.setenv(name, value)
    with pytest.raises(RuntimeError, match=name):
        validate()


@pytest.mark.parametrize("name", ["REMINDER_DAYS", "FOLLOW_UP_DAYS"])
@pytest.mark.parametrize("value", ["1", "5", "10", "365"])
def test_valid_days_are_accepted(environment, name, value):
    environment.setenv(name, value)
    validate()


@pytest.mark.parametrize(
    "name",
    [
        "EXTERNAL_COMMUNICATIONS",
        "OPERATIONAL_ALERTS",
        "PAYMENT_TRANSACTIONS",
        "COURIER_TRACKING",
    ],
)
def test_activation_flags_reject_unknown_values_and_training_approval(environment, name):
    environment.setenv(name, "yes")
    with pytest.raises(RuntimeError, match=name):
        validate()
    environment.setenv(name, "approved")
    environment.setenv("MEDLOOP_MODE", "training")
    with pytest.raises(RuntimeError, match="forbidden in training"):
        validate()
    environment.setenv("MEDLOOP_MODE", "test")
    validate()


@pytest.mark.parametrize("value", ["", "2", "yes", "true"])
def test_file_logging_flag_is_fail_closed(environment, value):
    environment.setenv("MEDLOOP_FILE_LOGS", value)
    with pytest.raises(RuntimeError, match="MEDLOOP_FILE_LOGS"):
        validate()


@pytest.mark.parametrize("value", ["0", "1"])
def test_file_logging_flag_accepts_off_and_on(environment, value):
    environment.setenv("MEDLOOP_FILE_LOGS", value)
    validate()


@pytest.fixture
def smtp_environment(environment, tmp_path):
    secret = tmp_path / "smtp-password"
    secret.write_text("synthetic", encoding="utf8")
    environment.setenv("ACCOUNT_EMAIL", "smtp")
    environment.setenv("EXTERNAL_COMMUNICATIONS", "approved")
    environment.setenv("SMTP_HOST", "smtp.example.test")
    environment.setenv("SMTP_USER", "medloop")
    environment.setenv("SMTP_FROM", "access@example.test")
    environment.setenv("SMTP_PASSWORD_FILE", str(secret))
    environment.setenv("ACCOUNT_MAIL_DIR", str(tmp_path / "mail"))
    return environment


@pytest.mark.parametrize("value", ["", "0", "-1", "65536", "abc", " 465"])
def test_smtp_port_is_bounded(smtp_environment, value):
    smtp_environment.setenv("SMTP_PORT", value)
    with pytest.raises(RuntimeError, match="account email port"):
        validate()


@pytest.mark.parametrize("value", ["1", "465", "65535"])
def test_valid_smtp_port_is_accepted(smtp_environment, value):
    smtp_environment.setenv("SMTP_PORT", value)
    validate()


def test_database_file_errors_do_not_expose_the_path(environment, tmp_path):
    environment.delenv("DATABASE_URL")
    missing = tmp_path / "private-secret-location"
    environment.setenv("DATABASE_URL_FILE", str(missing))
    with pytest.raises(RuntimeError) as caught:
        validate()
    assert str(caught.value) == "Managed database configuration is unreadable"
    assert str(missing) not in str(caught.value)


def test_database_file_is_loaded(environment, tmp_path):
    path = tmp_path / "database"
    path.write_text("postgresql://from-file\n", encoding="utf8")
    environment.setenv("DATABASE_URL_FILE", str(path))
    validate()
    assert os.environ["DATABASE_URL"] == "postgresql://from-file"


def test_proxy_trust_is_explicit(monkeypatch):
    from settings import trusted_proxies

    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    assert trusted_proxies() == ""
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "10.0.0.0/24,127.0.0.1")
    assert trusted_proxies() == "10.0.0.0/24,127.0.0.1"
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "*")
    with pytest.raises(RuntimeError):
        trusted_proxies()


def test_forged_forwarded_address_is_ignored():
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    service = FastAPI()

    @service.get("/")
    def address(request: Request):
        return {"address": request.client.host}

    proxy = ProxyHeadersMiddleware(service, trusted_hosts=["10.0.0.1"])
    for peer, expected in (("10.0.0.1", "203.0.113.8"), ("198.51.100.9", "198.51.100.9")):
        with TestClient(proxy, client=(peer, 1234)) as client:
            assert (
                client.get("/", headers={"x-forwarded-for": "203.0.113.8"}).json()["address"]
                == expected
            )
