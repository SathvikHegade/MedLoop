"""Exercise the real sinks using only non-sensitive test markers."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

import diagnostics

APP = Path(__file__).resolve().parents[1] / "production"


def exercise(env):
    run = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import logging
import diagnostics as d
d.configure("api")
d.report("request", request_id="1"*24, status=201, ms=33, body="private_marker")
d.report("request", request_id="private_marker", status="private_marker", ms=-1)
for name in ["uvicorn.access", "uvicorn.error", "psycopg.pool", "httpx", "medloop", ""]:
    try:
        raise ValueError("private_marker")
    except ValueError:
        logging.getLogger(name).exception("private_marker %s", "private_marker")
""",
        ],
        capture_output=True,
        check=True,
        env=env,
        cwd=APP,
        text=True,
    )
    assert run.stdout == "" and "private_marker" not in run.stderr
    records = [json.loads(line) for line in run.stderr.splitlines()]
    assert records[1] == dict(level="info", event="request", id="1" * 24, status=201, ms=33)
    assert records[2] == dict(level="info", event="request")
    assert [r["event"] for r in records[3:]] == ["runtime_error"] * 5
    return run.stderr


def test_console_only_and_optional_filtered_file(tmp_path):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path), MEDLOOP_MODE="training")
    env.pop("MEDLOOP_FILE_LOGS", None)
    exercise(env)
    assert not list(tmp_path.iterdir())
    env["MEDLOOP_FILE_LOGS"] = "1"
    exercise(dict(env, MEDLOOP_MODE="staging"))
    assert not list(tmp_path.iterdir())
    output = exercise(env)
    assert (tmp_path / "MedLoop/logs/api.log").read_text() == output


def test_no_project_or_unsafe_files(monkeypatch):
    for path in (
        "",
        "relative",
        str(Path(__file__).resolve().parent),
        str(Path(__file__).resolve().parent.parent),
    ):
        monkeypatch.setenv("LOCALAPPDATA", path)
        with pytest.raises(ValueError):
            diagnostics.file_handler("worker")
    with pytest.raises(ValueError):
        diagnostics.file_handler("../api")


def test_rotation_and_retention(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    sink = diagnostics.file_handler("worker")
    sink.setFormatter(diagnostics.SafeFormatter())
    target = Path(sink.baseFilename)
    assert sink.maxBytes == 5 * 1024 * 1024 and sink.backupCount == 3
    try:
        for i in range(5):
            sink.emit(logging.LogRecord("medloop", logging.ERROR, "", 0, "worker_retry", (), None))
            # Pad to just below the real cutoff without millions of diagnostic calls.
            sink.stream.write(" " * (sink.maxBytes - sink.stream.tell() - 2))
            sink.flush()
        sink.emit(logging.LogRecord("medloop", logging.ERROR, "", 0, "account_retry", (), None))
    finally:
        sink.close()
    assert {f.name for f in target.parent.iterdir()} == {
        "worker.log",
        "worker.log.1",
        "worker.log.2",
        "worker.log.3",
    }
    assert all(0 < f.stat().st_size <= diagnostics.LIMIT for f in target.parent.iterdir())
    assert json.loads(target.read_text())["event"] == "account_retry"


def test_failure_metadata_does_not_expose_message(caplog):
    with caplog.at_level(logging.ERROR, logger="medloop"):
        try:
            raise ValueError("confidential_marker")
        except ValueError as error:
            diagnostics.failure("worker_retry", error)
    rendered = diagnostics.SafeFormatter().format(caplog.records[-1])
    assert "confidential_marker" not in rendered
    assert json.loads(rendered)["error_type"] == "ValueError"
