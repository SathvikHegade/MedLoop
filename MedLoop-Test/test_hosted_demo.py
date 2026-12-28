"""Fail closed when a free-host worker exits or restricted configuration is absent."""

import pytest

import hosted_demo


@pytest.fixture
def configuration(monkeypatch):
    monkeypatch.setenv("MEDLOOP_MODE", "staging")
    monkeypatch.setenv("RESTRICTED_DEMO", "1")
    monkeypatch.setenv("VIRTUAL_FINANCE", "1")
    for key in ("EXTERNAL_COMMUNICATIONS", "PAYMENT_TRANSACTIONS", "COURIER_TRACKING"):
        monkeypatch.setenv(key, "off")
    monkeypatch.setattr(hosted_demo.signal, "signal", lambda *_: None)


def test_worker_exit_stops_api(configuration, monkeypatch):
    class Child:
        def __init__(self, command):
            self.worker = command[-1] == "worker"
            self.terminated = False

        def poll(self):
            return 1 if self.worker else 0 if self.terminated else None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout):
            return 0

    children = []

    def launch(command):
        child = Child(command)
        children.append(child)
        return child

    monkeypatch.setattr(hosted_demo.subprocess, "Popen", launch)
    with pytest.raises(RuntimeError, match="supervised service exited"):
        hosted_demo.supervise()
    assert len(children) == 2 and children[0].terminated


@pytest.mark.parametrize(
    "key,value",
    [
        ("MEDLOOP_MODE", "production"),
        ("RESTRICTED_DEMO", "0"),
        ("VIRTUAL_FINANCE", "0"),
        ("PAYMENT_TRANSACTIONS", "approved"),
    ],
)
def test_unsafe_host_configuration_rejected(configuration, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    monkeypatch.setattr(
        hosted_demo.subprocess, "Popen", lambda *_: pytest.fail("Process must not start")
    )
    with pytest.raises(ValueError, match="Restricted staging"):
        hosted_demo.supervise()
