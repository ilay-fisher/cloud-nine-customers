"""Where results go. Local disk always (out/reports/...). S3 + DynamoDB only when
S3_BUCKET / JOBS_TABLE are set (week 3, cloud phase). Credentials come from the
standard AWS chain: env vars / ~/.aws (local), LabRole task role (Fargate)."""
from __future__ import annotations

import logging
import mimetypes
import time
from pathlib import Path

log = logging.getLogger(__name__)
mimetypes.add_type("video/webm", ".webm")


class Storage:
    def __init__(self, cfg):
        self.cfg = cfg
        self.local_root = Path(cfg.output_dir)
        self.s3 = self.ddb = None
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
        """Updates the persona row: PK jobId, SK personaId (agree the exact attribute names with the infra owner)."""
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
        if status != "FAILED":  # a new or successful attempt: an earlier error no longer applies
            names["#err"] = "error"
            expression += " REMOVE #err"
        try:
            self.ddb.update_item(TableName=self.cfg.jobs_table,
                                 Key={"jobId": {"S": self.cfg.job_id}, "SK": {"S": self.cfg.persona}},
                                 UpdateExpression=expression,
                                 ExpressionAttributeNames=names, ExpressionAttributeValues=values)
        except Exception as e:  # noqa: BLE001 - never fail the run on a status write
            log.warning("DynamoDB status update failed: %s", e)
