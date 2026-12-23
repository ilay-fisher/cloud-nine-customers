"""All runtime settings come from environment variables so the same code runs
locally (CLI flags override env) and inside the Fargate container (env only)."""
from __future__ import annotations

import math
import os
import re
import uuid
from dataclasses import dataclass, field


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def _env_number(name: str, default, cast):
    """A value that is not a number is kept as text, so validate() can report it like any other bad
    setting (with a FAILED status) instead of the process dying while Config is built."""
    raw = _env(name, str(default))
    try:
        return cast(raw)
    except ValueError:
        return raw


def _env_int(name: str, default: int) -> int:
    return _env_number(name, default, int)


def _env_float(name: str, default: float) -> float:
    return _env_number(name, default, float)


NUMERIC = {"max_steps": "MAX_STEPS", "step_delay_min": "STEP_DELAY_MIN", "step_delay_max": "STEP_DELAY_MAX",
           "max_runtime_s": "MAX_RUNTIME_SECONDS", "loop_repeat_limit": "LOOP_REPEAT_LIMIT",
           "image_max_width": "IMAGE_MAX_WIDTH", "summary_images": "SUMMARY_IMAGES",
           "handoff_timeout_s": "HANDOFF_TIMEOUT_SECONDS"}


SAFE_ID = r"[A-Za-z0-9_\-]+"
MIN_RUNTIME_S = 30     # less leaves no room for even one step
MIN_STEP_DELAY_S = 2   # course safety rule; only the mock, which calls nobody, may go faster


@dataclass
class Config:
    # Job (matches the POST /jobs contract; one container = one persona)
    job_id: str = field(default_factory=lambda: _env("JOB_ID", f"local-{uuid.uuid4().hex[:8]}"))
    url: str = field(default_factory=lambda: _env("URL", "http://localhost:8000/index.html"))
    goal: str = field(default_factory=lambda: _env("GOAL", "מצא מוצר מתחת ל-100 ש\"ח והגע למסך התשלום"))
    persona: str = field(default_factory=lambda: _env("PERSONA", "non_tech_user"))
    viewport: str = field(default_factory=lambda: _env("VIEWPORT", "desktop"))  # desktop | mobile

    # Safety (mandatory per course rules)
    max_steps: int = field(default_factory=lambda: _env_int("MAX_STEPS", 10))          # hard cap 8-10
    step_delay_min: float = field(default_factory=lambda: _env_float("STEP_DELAY_MIN", 2.0))
    step_delay_max: float = field(default_factory=lambda: _env_float("STEP_DELAY_MAX", 3.0))
    # Steps + summary. The 180 s task timeout also counts container start, so the default leaves room for it
    # (arithmetic in agent.py). The handoff provider needs much more.
    max_runtime_s: int = field(default_factory=lambda: _env_int("MAX_RUNTIME_SECONDS", 100))
    loop_repeat_limit: int = field(default_factory=lambda: _env_int("LOOP_REPEAT_LIMIT", 3))
    allowed_hosts: str = field(default_factory=lambda: _env("ALLOWED_HOSTS", ""))  # comma list; empty = start URL's host only

    # LLM
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "mock"))  # mock | anthropic | gemini | openai | bedrock | handoff
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL", "gemini-3.5-flash-lite"))      # cheap: every step
    gemini_summary_model: str = field(default_factory=lambda: _env("GEMINI_SUMMARY_MODEL", "gemini-3.6-flash"))  # stronger: once per run
    anthropic_model: str = field(default_factory=lambda: _env("ANTHROPIC_MODEL", "claude-haiku-5-5"))
    anthropic_summary_model: str | None = field(default_factory=lambda: _env("ANTHROPIC_SUMMARY_MODEL"))
    openai_summary_model: str | None = field(default_factory=lambda: _env("OPENAI_SUMMARY_MODEL"))
    bedrock_summary_model_id: str | None = field(default_factory=lambda: _env("BEDROCK_SUMMARY_MODEL_ID"))
    # Observation (token saving)
    observation_mode: str = field(default_factory=lambda: _env("OBSERVATION_MODE", "hybrid"))  # hybrid | text
    image_max_width: int = field(default_factory=lambda: _env_int("IMAGE_MAX_WIDTH", 768))
    summary_images: int = field(default_factory=lambda: _env_int("SUMMARY_IMAGES", 4))  # screenshots the critique model re-checks
    bedrock_model_id: str = field(default_factory=lambda: _env("BEDROCK_MODEL_ID", "anthropic.claude-3-haiku-20240307-v1:0"))
    aws_region: str = field(default_factory=lambda: _env("AWS_REGION", _env("AWS_DEFAULT_REGION", "us-east-1")))
    openai_base_url: str = field(default_factory=lambda: _env("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", "gpt-4o-mini"))
    handoff_dir: str | None = field(default_factory=lambda: _env("HANDOFF_DIR"))  # handoff provider only
    handoff_timeout_s: float = field(default_factory=lambda: _env_float("HANDOFF_TIMEOUT_SECONDS", 600))
    language: str = field(default_factory=lambda: _env("REPORT_LANGUAGE", "auto"))  # auto | he | en

    # Output
    output_dir: str = field(default_factory=lambda: _env("OUTPUT_DIR", "./out"))
    s3_bucket: str | None = field(default_factory=lambda: _env("S3_BUCKET"))
    jobs_table: str | None = field(default_factory=lambda: _env("JOBS_TABLE"))
    headless: bool = field(default_factory=lambda: _env("HEADLESS", "1") != "0")
    chromium_path: str | None = field(default_factory=lambda: _env("CHROMIUM_EXECUTABLE"))

    @property
    def report_prefix(self) -> str:
        return f"reports/{self.job_id}/{self.persona}"

    @property
    def ids_usable(self) -> bool:
        """True when job id and persona are safe to use in S3 keys and as the DynamoDB key."""
        return all(re.fullmatch(SAFE_ID, v or "") for v in (self.job_id, self.persona))

    @property
    def resolved_handoff_dir(self) -> str:
        return self.handoff_dir or os.path.join(self.output_dir, "handoff", self.job_id, self.persona)

    @property
    def resolved_language(self) -> str:
        if self.language in ("he", "en"):
            return self.language
        return "he" if re.search(r"[֐-׿]", self.goal or "") else "en"

    def validate(self) -> None:
        for attr, env_name in NUMERIC.items():
            if isinstance(getattr(self, attr), str):
                raise ValueError(f"{env_name} must be a number")
        for attr, env_name in NUMERIC.items():
            if not math.isfinite(getattr(self, attr)):
                raise ValueError(f"{env_name} must be a finite number")
        if self.max_runtime_s < MIN_RUNTIME_S:
            raise ValueError(f"MAX_RUNTIME_SECONDS must be at least {MIN_RUNTIME_S}")
        if not 1 <= self.max_steps <= 10:
            raise ValueError("MAX_STEPS must be between 1 and 10 (course safety cap)")
        if self.step_delay_min < 0 or self.step_delay_max < self.step_delay_min:
            raise ValueError("bad STEP_DELAY_MIN/MAX")
        if self.llm_provider != "mock" and self.step_delay_min < MIN_STEP_DELAY_S:
            raise ValueError(f"STEP_DELAY_MIN must be at least {MIN_STEP_DELAY_S} (course safety rule)")
        if self.observation_mode not in ("hybrid", "text"):
            raise ValueError("OBSERVATION_MODE must be hybrid or text")
        if self.viewport not in ("desktop", "mobile"):
            raise ValueError("VIEWPORT must be desktop or mobile")
        if not re.fullmatch(SAFE_ID, self.job_id or ""):
            raise ValueError("JOB_ID may only contain letters, digits, _ and -")
