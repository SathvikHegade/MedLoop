"""Mount an ECS-injected DSN privately, then start the selected application process."""

import os
import sys
from pathlib import Path


def main():
    commands = {
        "api": ["serve.py", "--container"],
        "worker": ["service.py"],
        "migrate": ["db.py"],
    }
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise ValueError("Choose an approved service command")
    secret = os.environ.pop("MEDLOOP_SECRET_DSN")
    path = Path("/tmp/medloop-database")
    with path.open("x", encoding="utf8") as output:
        os.chmod(path, 0o600)
        output.write(secret)
    os.environ["DATABASE_URL_FILE"] = str(path)
    os.execv(sys.executable, [sys.executable, "-B", *commands[sys.argv[1]]])


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Cloud service startup failed. Check the managed configuration.")
