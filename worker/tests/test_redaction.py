"""AWS secrets with a stray newline end up inside botocore's "Invalid header value" message. It must not
reach any log or file. Local dead endpoint and dummy values only."""
import logging
import sys

import boto3
import pytest

import run as cli

TOKEN = "dummyTok-Qa9Ws8Ed7Rf6Tg5Yh4Uj3Ik2Ol1"


def _leaks(text):
    return [TOKEN[i:i + 8] for i in range(len(TOKEN) - 7) if TOKEN[i:i + 8] in text]


@pytest.fixture
def cli_env(env, stub_url, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["run.py"])
    monkeypatch.setenv("JOB_ID", "job-aws")
    monkeypatch.setenv("PERSONA", "non_tech_user")
    monkeypatch.setenv("URL", stub_url)
    monkeypatch.setenv("MAX_STEPS", "2")
    return env


@pytest.mark.parametrize("token", [TOKEN + "\n", TOKEN[:19] + "\n" + TOKEN[19:]])
def test_session_token_never_reaches_logs_or_files(cli_env, monkeypatch, caplog, capsys, token):
    monkeypatch.setattr(boto3, "DEFAULT_SESSION", None)  # it caches credentials across tests
    caplog.set_level(logging.INFO)
    for name, value in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
                        "AWS_SESSION_TOKEN": token, "AWS_REGION": "us-east-1",
                        "AWS_SHARED_CREDENTIALS_FILE": "/dev/null", "AWS_CONFIG_FILE": "/dev/null",
                        "AWS_EC2_METADATA_DISABLED": "true", "AWS_ENDPOINT_URL": "http://127.0.0.1:9",
                        "NO_PROXY": "127.0.0.1", "S3_BUCKET": "b", "JOBS_TABLE": "t"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("ux_agent.storage.time.sleep", lambda s: None)
    assert cli.main() == 1
    assert "DynamoDB status update failed" in caplog.text and "Invalid header value" in caplog.text
    out = capsys.readouterr()
    files = "".join(p.read_text() for p in cli_env.rglob("*.json"))
    assert not _leaks(caplog.text + files + out.out + out.err)


def test_an_uncaught_error_is_logged_redacted(cli_env, monkeypatch, caplog, capsys):
    monkeypatch.setenv("AWS_SESSION_TOKEN", TOKEN + "\n")

    def boom(cfg):
        raise ValueError(f"Invalid header value {(TOKEN + chr(10)).encode()!r}")

    monkeypatch.setattr(cli, "run", boom)
    assert cli.main() == 1
    assert "ValueError" in caplog.text and not _leaks(caplog.text + capsys.readouterr().err)
