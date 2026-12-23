"""Shared fixtures for the script tests: a throwaway copy of the repo and fake CLIs first on PATH.

PS_EXE picks the shell under test: `pwsh` (default) or `powershell` (Windows PowerShell 5.1).
"""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PS_EXE = os.environ.get("PS_EXE", "pwsh")


class Sandbox:
    def __init__(self, root: Path):
        self.repo = root / "repo"
        self.state = root / "state"
        self.tmp = root / "temp dir"  # a space, as in many Windows profile paths
        bin_dir = root / "bin"
        for d in (self.state, self.tmp, bin_dir):
            d.mkdir()
        shutil.copytree(REPO / "infra-backend", self.repo / "infra-backend",
                        ignore=shutil.ignore_patterns("tests"))
        shutil.copytree(REPO / "aws-export", self.repo / "aws-export")
        for d in ("worker", "frontend", "demo-site"):
            (self.repo / d).mkdir()
        fake = Path(__file__).with_name("fake_cli.py")
        # npm.cmd exists only on Windows; CloudShell and other Linux shells have plain npm
        # df is POSIX only: the scripts do not look at free disk space on Windows
        for tool in ("aws", "docker", "npm") + (() if os.name == "nt" else ("df",)):
            if os.name == "nt":
                (bin_dir / f"{tool}.cmd").write_text(f'@"{sys.executable}" "{fake}" {tool} %*\r\n')
            else:
                shim = bin_dir / tool
                shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" {tool} "$@"\n')
                shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("AWS_")}
        path_key = next((k for k in self.env if k.upper() == "PATH"), "PATH")
        self.env[path_key] = str(bin_dir) + os.pathsep + self.env[path_key]
        self.env["FAKE_STATE_DIR"] = str(self.state)
        # Windows reads TMP/TEMP; elsewhere TEMP is normally unset, which is the case under test
        self.env.pop("TEMP", None)
        keys = ("TMP", "TEMP") if os.name == "nt" else ("TMPDIR",)
        for key in keys:
            self.env[key] = str(self.tmp)

    def run(self, *ps_args, scenario=None, env=None):
        full_env = {**self.env, "FAKE_SCENARIO": json.dumps(scenario or {}), **(env or {})}
        command = [PS_EXE, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", *ps_args]
        return subprocess.run(command, cwd=self.repo, env=full_env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180)

    def script(self, name, *args, **kwargs):
        return self.run("-File", str(self.repo / "infra-backend" / name), *args, **kwargs)

    def calls(self, tool="aws"):
        log = self.state / "calls.jsonl"
        if not log.is_file():
            return []
        records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        return [r for r in records if r["tool"] == tool]

    def temp_dirs(self):
        """{directory: mode} of every file the fake aws was handed."""
        return {d: mode for call in self.calls() for d, mode in call["dirs"].items()}

    def leftovers(self):
        return sorted(p.name for p in self.tmp.glob("cloud-nine*"))

    def world(self):
        return json.loads((self.state / "world.json").read_text())


@pytest.fixture
def sandbox(tmp_path):
    return Sandbox(tmp_path)
