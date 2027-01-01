"""Supervise API and durable worker together for an explicitly restricted hosted demo.

Free hosts can suspend this entire process while idle. This is unsuitable for
continuous reminder guarantees. Production remains locked by settings.validate.
"""

import os
import signal
import subprocess
import sys
from threading import Event

from diagnostics import configure, failure
from public_demo import enabled as public_demo


def supervise(stop=None):
    virtual = os.getenv("VIRTUAL_FINANCE", "0")
    if (
        os.getenv("MEDLOOP_MODE") != "staging"
        or os.getenv("RESTRICTED_DEMO") != "1"
        or (virtual != "0" if public_demo() else virtual != "1")
        or any(
            os.getenv(key, "off") != "off"
            for key in (
                "EXTERNAL_COMMUNICATIONS",
                "PAYMENT_TRANSACTIONS",
                "COURIER_TRACKING",
            )
        )
    ):
        raise ValueError(
            "Restricted staging with virtual finances and disabled external services required"
        )
    stop = stop or Event()
    if stop is not None:
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        signal.signal(signal.SIGINT, lambda *_: stop.set())
    children = []
    try:
        for command in ("api", "worker"):
            children.append(subprocess.Popen([sys.executable, "-B", "cloud_entry.py", command]))
        while not stop.wait(0.5):
            if any(child.poll() is not None for child in children):
                raise RuntimeError("A supervised service exited")
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)


if __name__ == "__main__":
    configure("supervisor")
    try:
        supervise()
    except Exception as error:
        failure("runtime_error", error)
        sys.exit(1)
