"""Local MedLoop training launcher. Uses only the Python standard library."""

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parent


def available_port():
    # Keep the existing 8000 and 8001 installations out of the test project.
    for wanted in (*range(8002, 8013), 0):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", wanted))
            except OSError:
                continue
            return sock.getsockname()[1]
    raise RuntimeError("No local test port was available.")


def settings(create, root=ROOT):
    path = root / ".env"
    if path.exists() and not path.read_text(encoding="utf-8-sig").strip():
        raise RuntimeError(
            "The existing .env is empty. It was left unchanged. "
            "Restore this test package's original .env or remove the empty file and run setup again."
        )
    if not path.exists():
        if not create:
            raise RuntimeError("No saved test settings in this folder.")
        data = {
            "COMPOSE_PROJECT_NAME": "medloop-test-" + secrets.token_hex(5),
            "MEDLOOP_PORT": str(available_port()),
            "DB_PASSWORD": secrets.token_hex(24),
            "DEMO_SECRET": secrets.token_hex(12),
        }
        with path.open("x", encoding="utf-8") as output:
            for name, value in data.items():
                output.write(name + "=" + value + "\n")
        print("Created settings for a separate local test database.")
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and not name.startswith("#"):
            values[name] = value.strip()
    rules = {
        "COMPOSE_PROJECT_NAME": r"medloop-test-[0-9a-f]{10}",
        "MEDLOOP_PORT": r"[0-9]{4,5}",
        "DB_PASSWORD": r"[0-9a-f]{48}",
        "DEMO_SECRET": r"[0-9a-f]{24}",
    }
    if not all(re.fullmatch(rule, values.get(k, "")) for k, rule in rules.items()):
        raise RuntimeError(
            "The existing .env does not match this test package. It was left unchanged. "
            "Extract the ZIP into a fresh folder or restore this test folder's original .env."
        )
    if not 1024 <= int(values["MEDLOOP_PORT"]) <= 65535:
        raise RuntimeError("MEDLOOP_PORT must be between 1024 and 65535.")
    result = {key: values[key] for key in rules}
    for key in ("MEDLOOP_EMPTY", "VIRTUAL_FINANCE"):
        if key in values:
            if values[key] not in ("0", "1"):
                raise RuntimeError("Invalid " + key + " setting.")
            result[key] = values[key]
    return result


def ready(url):
    opener = build_opener(ProxyHandler({}))
    for _ in range(45):
        try:
            with opener.open(url + "api/health", timeout=2) as response:
                if json.load(response).get("ready") is True:
                    return
        except (OSError, URLError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError("The API did not become ready. Run python setup_local.py logs.")


def login_menu(secret):
    print("Staff usernames: clinic, pharmacy, ops. Sign out before switching roles.")
    print("The patient simulator is linked under 'Need help signing in?'.")
    print("Only copy test credentials on a private device. Clear your clipboard after use.")
    while True:
        try:
            key = (
                input("Copy staff password [S], copy Meera's patient code [P], or close [Enter]: ")
                .strip()
                .lower()
            )
        except EOFError:
            return
        if not key:
            return
        if key not in ("p", "s"):
            continue
        value = secret + ("0" if key == "p" else "")
        # No credentials in shell arguments, logs or URLs.
        clip = Path(os.environ["SystemRoot"]) / "System32" / "clip.exe"
        subprocess.run([str(clip)], input=value.encode("ascii"), check=True)
        print("Copied. Paste it in the sign-in form with Ctrl+V.")


def main(action):
    if action not in ("setup", "start", "start-empty", "stop", "logs"):
        raise RuntimeError("Use setup, start, stop or logs.")
    had_settings = (ROOT / ".env").exists()
    cfg = settings(action in ("setup", "start", "start-empty"))
    if action == "start-empty" and had_settings and cfg.get("MEDLOOP_EMPTY") != "1":
        raise RuntimeError(
            "This folder already has saved sample-installation settings. They were preserved. "
            "An empty installation needs its own database and settings. Do not delete or reset the existing database."
        )
    if action == "setup":
        print("Local settings are in .env. Keep this file private.")
        return
    env = dict(os.environ)
    env.update(cfg)
    if action == "start-empty":
        env["MEDLOOP_EMPTY"] = "1"
        env["VIRTUAL_FINANCE"] = "1"
        if cfg.get("MEDLOOP_EMPTY") != "1" or cfg.get("VIRTUAL_FINANCE") != "1":
            with (ROOT / ".env").open("a", encoding="utf8") as configuration:
                configuration.write("\nMEDLOOP_EMPTY=1\nVIRTUAL_FINANCE=1\n")
        cfg.update(MEDLOOP_EMPTY="1", VIRTUAL_FINANCE="1")
    cmd = [
        "docker",
        "compose",
        "--project-name",
        cfg["COMPOSE_PROJECT_NAME"],
        "--env-file",
        ".env",
        "-f",
        "compose.yaml",
    ]

    def run(*args):
        subprocess.run(cmd + list(args), cwd=ROOT, env=env, check=True)

    if action == "stop":
        run("down")
        print("Stopped. Test data is saved.")
        return
    if action == "logs":
        run("logs", "--tail=50", "init", "api", "worker")
        return
    run("config", "--quiet")
    run("up", "-d", "--build")
    url = "http://127.0.0.1:" + cfg["MEDLOOP_PORT"] + "/"
    ready(url)
    print("MedLoop is ready at " + url)
    if cfg.get("MEDLOOP_EMPTY") == "1":
        print(
            "Application installation ready. Bootstrap the platform administrator privately before registering organisations."
        )
    print("Closing this window leaves the app running. Run Stop MedLoop to stop it.")
    if os.getenv("MEDLOOP_NO_OPEN") != "1":
        webbrowser.open(url)
    if (
        cfg.get("MEDLOOP_EMPTY") != "1"
        and os.name == "nt"
        and sys.stdin.isatty()
        and os.getenv("MEDLOOP_NO_OPEN") != "1"
    ):
        login_menu(cfg["DEMO_SECRET"])


def entry(action):
    os.umask(0o077)
    try:
        main(action)
    except RuntimeError as error:
        print("MedLoop could not finish the requested operation.", file=sys.stderr)
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError):
        print("MedLoop could not finish the requested operation.", file=sys.stderr)
        print(
            "Check that Docker Desktop is running with Linux containers. Keep your .env file.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(entry(sys.argv[1] if len(sys.argv) > 1 else "setup"))
