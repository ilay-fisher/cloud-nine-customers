"""Checks on tracked files: no secrets, INSTALL.md matches deploy.ps1, line endings."""
import re
import subprocess

from conftest import REPO


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), "-c", "core.quotepath=false", *args], check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout


def test_no_secrets_in_tracked_files():
    patterns = [r"AIza[0-9A-Za-z_\-]{30,}", r"\b(AKIA|ASIA)[0-9A-Z]{16}\b", r"sk-ant-(?!test)[0-9A-Za-z_\-]{20,}",
                r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                r"-(AdminPassword|UserPassword|GeminiApiKey)\s+[\"'](?!<|test-|Test-)[^\"'$]+[\"']"]
    hits = []
    for name in git("ls-files").splitlines():
        text = (REPO / name).read_bytes().decode("utf-8", errors="ignore")
        hits += [name for p in patterns if re.search(p, text)]
    assert hits == []  # file names only: never print a matched value


def install_md():
    raw = (REPO / "infra-backend" / "INSTALL.md").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "INSTALL.md must be UTF-8 without BOM"
    return raw.decode("utf-8")


def script_params(name):
    text = (REPO / "infra-backend" / name).read_text("utf-8")
    block = text[text.index("param("):text.index("\n)", text.index("param("))]
    # every parameter is declared as [type]$Name; its attributes are in the text before it
    parts = re.split(r"\[(?:string|switch)\]\$(\w+)", block)
    params = set(parts[1::2])
    mandatory = {name for before, name in zip(parts[::2], parts[1::2]) if "Mandatory" in before}
    return params, mandatory


def test_install_commands_match_the_scripts():
    text = install_md()
    for script, expected in (("deploy.ps1", {"AdminPassword", "UserPassword"}),
                             ("verify-job.ps1", {"JobId"})):
        params, mandatory = script_params(script)
        assert mandatory == expected
        commands = re.findall(rf"^ *\.[\\/]{re.escape(script)} (.*)$", text, re.M)
        assert commands, f"no run command for {script}"
        for command in commands:
            used = set(re.findall(r"(?<!\S)-(\w+)", command))
            assert mandatory <= used <= params, command
            if script == "deploy.ps1":
                assert "GeminiApiKey" in used or "-LlmProvider mock" in command, command


def test_install_md_documents_the_mock_provider():
    text = install_md()
    assert "-LlmProvider mock" in text and "מדומים" in text


def test_install_md_history_note():
    assert "היסטוריית" in install_md()


def test_text_files_are_lf_and_ps1_safe_for_windows():
    def attr(path):
        return git("check-attr", "eol", "--", path).strip().rsplit(": ", 1)[1]

    for path in ("aws-export/lambdas/x/lambda_function.py", "a.json", "a.sh", "worker/Dockerfile", "a.md"):
        assert attr(path) == "lf", path
    assert attr("infra-backend/deploy.ps1") == "crlf"
    assert git("check-attr", "text", "--", "a.png").strip().endswith("unset")
    # nothing in the repository itself has CRLF, so the attributes renormalise nothing
    assert not [line for line in git("ls-files", "--eol").splitlines() if line.startswith(("i/crlf", "i/mixed"))]
