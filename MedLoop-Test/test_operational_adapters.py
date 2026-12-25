"""Local-only checks for newly implemented operational boundaries."""

import json

import pytest

import mail_transport
from provider_http import ProviderTransport


def test_mail_requires_approval_and_persists_private_job(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDLOOP_MODE", "staging")
    monkeypatch.setenv("ACCOUNT_EMAIL", "smtp")
    monkeypatch.setenv("ACCOUNT_MAIL_DIR", str(tmp_path))
    monkeypatch.setenv("EXTERNAL_COMMUNICATIONS", "off")
    token = "a" * 48
    assert not mail_transport.enqueue("staff@example.test", "reset", "fictional", token)
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setenv("EXTERNAL_COMMUNICATIONS", "approved")
    assert mail_transport.enqueue("staff@example.test", "reset", "fictional", token)
    files = list(tmp_path.glob("*.pending"))
    assert len(files) == 1
    record = json.loads(files[0].read_text())
    assert record["token"] == token
    assert record["kind"] == "reset"
    assert not mail_transport.enqueue("invalid\n@example.test", "reset", "fictional", token)
    monkeypatch.setenv("MEDLOOP_MODE", "training")
    assert not mail_transport.enqueue("staff@example.test", "reset", "fictional", token)


def test_uncommitted_mail_never_reaches_transport(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDLOOP_MODE", "staging")
    monkeypatch.setenv("ACCOUNT_EMAIL", "smtp")
    monkeypatch.setenv("ACCOUNT_MAIL_DIR", str(tmp_path))
    monkeypatch.setenv("EXTERNAL_COMMUNICATIONS", "approved")
    assert mail_transport.enqueue("staff@example.test", "activate", "fictional", "a" * 48)
    path = next(tmp_path.glob("*.pending"))
    record = json.loads(path.read_text())
    record["created"] -= 20
    path.write_text(json.dumps(record))
    monkeypatch.setattr(mail_transport, "eligible", lambda _: False)

    def unexpected_send(_):
        pytest.fail("Uncommitted activation reached SMTP")

    monkeypatch.setattr(mail_transport, "send", unexpected_send)
    mail_transport.drain()
    assert path.exists()


def test_provider_transport_denies_unapproved_or_redirected_destination(monkeypatch):
    transport = ProviderTransport("twilio")
    monkeypatch.setenv("EXTERNAL_COMMUNICATIONS", "off")
    with pytest.raises(ValueError, match="activation"):
        transport.post("https://api.twilio.com/")
    monkeypatch.setenv("EXTERNAL_COMMUNICATIONS", "approved")
    for destination in (
        "http://api.twilio.com/",
        "https://example.test/",
        "https://api.twilio.com:8443/",
    ):
        with pytest.raises(ValueError, match="destination"):
            transport.post(destination)
    monkeypatch.setenv("COURIER_TRACKING", "approved")
    with pytest.raises(ValueError, match="tracking only"):
        ProviderTransport("shiprocket").post("https://apiv2.shiprocket.in/")
