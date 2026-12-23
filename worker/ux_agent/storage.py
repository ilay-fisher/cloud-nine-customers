"""Where results go. Local disk always (out/reports/...). S3 + DynamoDB only when
S3_BUCKET / JOBS_TABLE are set (week 3, cloud phase). Credentials come from the
standard AWS chain: env vars / ~/.aws (local), LabRole task role (Fargate)."""
from __future__ import annotations

import logging
import mimetypes
import time
from pathlib import Path

from .redact import redact

log = logging.getLogger(__name__)
FINAL_WRITE_TRIES = 3
mimetypes.add_type("video/webm", ".webm")


class Storage:
    def __init__(self, cfg):
        self.cfg = cfg
        self.local_root = Path(cfg.output_dir)
        self.s3 = self.ddb = None
        self.retry_until = float("inf")  # time.monotonic(): no status retry starts after this
        self.final_status_lost = False
        if cfg.s3_bucket or cfg.jobs_table:
            import boto3
            from botocore.config import Config as BotoConfig
            # Short timeouts: these calls run after the runtime budget, inside the task timeout.
            boto_cfg = BotoConfig(connect_timeout=3, read_timeout=8, retries={"total_max_attempts": 2})
            if cfg.s3_bucket:
                self.s3 = boto3.client("s3", region_name=cfg.aws_region, config=boto_cfg)
            if cfg.jobs_table:
                self.ddb = boto3.client("dynamodb", region_name=cfg.aws_region, config=boto_cfg)

    def local_path(self, key: str) -> Path:
        p = self.local_root / key
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def upload_prefix(self, prefix: str) -> int:
        """Uploads every local file under prefix to the same S3 key. Returns file count.
        report.json goes last, so a reader never sees a report whose files are missing. Raises on failure."""
        if not self.s3:
            return 0
        n = 0
        files = (self.local_root / prefix).rglob("*")
        for f in sorted(files, key=lambda p: (p.name == "report.json", p)):
            if f.is_file():
                key = f.relative_to(self.local_root).as_posix()
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                self.s3.upload_file(str(f), self.cfg.s3_bucket, key, ExtraArgs={"ContentType": ctype})
                n += 1
        log.info("uploaded %d files to s3://%s/%s", n, self.cfg.s3_bucket, prefix)
        return n

    def set_status(self, status: str, **extra) -> None:
        """Updates the persona row: partition key jobId, sort key itemType = PERSONA#<personaId>. get-job and
        finalize-job select persona rows by that prefix; the job's METADATA row is never written here.
        RUNNING is best effort. A final status is tried a few times; if it still fails, final_status_lost is set.
        FAILED removes the score and report key of an earlier attempt unless this one gives them."""
        if not self.ddb:
            return
        names = {"#s": "status", "#u": "updatedAt"}
        values = {":s": {"S": status}, ":u": {"N": str(int(time.time()))}}
        sets = ["#s = :s", "#u = :u"]
        for i, (k, v) in enumerate(extra.items()):
            names[f"#e{i}"] = k
            values[f":e{i}"] = {"N": str(v)} if isinstance(v, (int, float)) else {"S": str(v)}
            sets.append(f"#e{i} = :e{i}")
        expression = "SET " + ", ".join(sets)
        # a new or successful attempt makes an old error stale; a failed one an old score and report
        stale = [k for k in ("uxScore", "reportKey") if k not in extra] if status == "FAILED" else ["error"]
        for i, k in enumerate(stale):
            names[f"#r{i}"] = k
        if stale:
            expression += " REMOVE " + ", ".join(f"#r{i}" for i in range(len(stale)))
        tries = 1 if status == "RUNNING" else FINAL_WRITE_TRIES
        key = {"jobId": {"S": self.cfg.job_id}, "itemType": {"S": f"PERSONA#{self.cfg.persona}"}}
        for attempt in range(1, tries + 1):
            try:
                self.ddb.update_item(TableName=self.cfg.jobs_table,
                                     Key=key,
                                     UpdateExpression=expression,
                                     ExpressionAttributeNames=names, ExpressionAttributeValues=values)
                return
            except Exception as e:  # noqa: BLE001 - reported at the end of the run
                log.warning("DynamoDB status update failed (%s, try %d): %s", status, attempt, redact(str(e)))
            if attempt == tries or time.monotonic() + attempt > self.retry_until:
                break
            time.sleep(attempt)
        if status != "RUNNING":
            self.final_status_lost = True
