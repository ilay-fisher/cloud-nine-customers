""".env.example must list every setting and be safe for `docker run --env-file`."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_LINES = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
SECRETS = {"GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"}


def test_no_inline_comments():
    """docker --env-file takes everything after "=" as the value, comments included."""
    bad = [ln for ln in ENV_LINES if ln and not ln.startswith("#")
           and not (re.fullmatch(r"[A-Z][A-Z0-9_]*=.*", ln) and not re.search(r"\s#|\s$", ln))]
    assert bad == []


def test_every_setting_is_listed_and_no_secret_has_a_value():
    code = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "ux_agent").glob("*.py"))
    names = set(re.findall(r'(?:_env(?:_int|_float)?|environ\.get)\(\s*"([A-Z0-9_]+)"', code))
    listed = {m.group(1): m.group(2) for ln in ENV_LINES if (m := re.match(r"(?:# )?([A-Z][A-Z0-9_]*)=(.*)", ln))}
    assert names | SECRETS <= set(listed), sorted((names | SECRETS) - set(listed))
    assert all(listed[k] in ("", "...") for k in SECRETS)


def test_local_virtualenv_is_ignored():
    for name in (".gitignore", ".dockerignore"):
        assert ".venv/" in (ROOT / name).read_text().split()


def test_claude_sdk_is_pinned_to_the_tested_version():
    lines = (ROOT / "requirements.txt").read_text().split("\n")
    assert any(re.match(r"anthropic==2\.25\.0\b", ln) for ln in lines)


def test_env_file_does_not_break_the_docker_image():
    """docker --env-file overrides the image: ./out is not writable for pwuser in /app."""
    assert not any(ln.startswith(("OUTPUT_DIR=", "LLM_PROVIDER=")) for ln in ENV_LINES)
