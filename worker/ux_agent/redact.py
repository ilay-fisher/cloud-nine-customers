"""Keeps secrets out of everything the worker logs or stores. Exception text can quote a header value,
so it goes through here first."""
from __future__ import annotations

import os
import re
from urllib.parse import quote, quote_plus


def redact(text: str) -> str:
    """Removes secret env values from text that goes to logs or debug.json."""
    forms = set()
    for name, value in os.environ.items():
        if value and len(value) > 7 and name.endswith(("_API_KEY", "_TOKEN", "_SECRET_ACCESS_KEY")):
            for v in (value, value.strip()):  # as set, as sent, and as error messages may escape it
                forms |= {v, repr(v)[1:-1], repr(v.encode("utf-8", "replace"))[2:-1],
                          quote(v), quote(v, safe=""), quote_plus(v)}
    for form in sorted(forms, key=len, reverse=True):
        if len(form) > 7:
            text = text.replace(form, "***")
    return text


def short_error(e: Exception) -> str:
    """One line for the final log, debug stopReason and the DynamoDB `error` attribute: type plus
    first message line, at most 200 characters, without secrets or local paths."""
    first = (redact(str(e)).strip().splitlines() or [""])[0]  # redact first: a key may hold a newline
    first = re.sub(r"(?<![\w:/.])/(?:[^/\s'\"]+/)+[^/\s'\"]*", "<path>", first)
    return f"{type(e).__name__}: {first}"[:200]
