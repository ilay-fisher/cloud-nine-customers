# Features: F09 Compute final UX score & prepare SNS email summary
# A killed or timed-out worker cannot write its own status, so this function marks every persona
# that has not finished as FAILED before summing up the job.
import os
import time
from datetime import datetime, timezone
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
TABLE_NAME = os.environ["TABLE_NAME"]
FRONTEND_URL = os.environ.get(
    "FRONTEND_URL",
    "http://cloud-nine-frontend-tti-2026.s3-website-us-east-1.amazonaws.com",
)
FINISHED = ("COMPLETED", "FAILED")


def mark_failed(table, job_id, item_type):
    """Writes FAILED on a persona row that has not finished (creating it if missing) and returns
    the row. A row the worker finished in the meantime is returned unchanged."""
    key = {"jobId": job_id, "itemType": item_type}
    try:
        return table.update_item(
            Key=key,
            UpdateExpression="SET #s = :failed, #e = :error, updatedAt = :now REMOVE uxScore, reportKey",
            ConditionExpression="attribute_not_exists(#s) OR NOT #s IN (:completed, :failed)",
            ExpressionAttributeNames={"#s": "status", "#e": "error"},
            ExpressionAttributeValues={
                ":completed": "COMPLETED",
                ":failed": "FAILED",
                ":error": "The worker did not finish (stopped, timed out or failed to start)",
                ":now": int(time.time()),
            },
            ReturnValues="ALL_NEW",
        )["Attributes"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return table.get_item(Key=key, ConsistentRead=True)["Item"]


def lambda_handler(event, context):
    job_id = event.get("jobId")
    if not job_id:
        raise ValueError("jobId is required")

    table = dynamodb.Table(TABLE_NAME)
    result = table.query(KeyConditionExpression=Key("jobId").eq(job_id), ConsistentRead=True)
    items = result.get("Items", [])

    meta = next((i for i in items if i.get("itemType") == "METADATA"), {})
    rows = {
        item["itemType"]: item for item in items
        if str(item.get("itemType", "")).startswith("PERSONA#")
    }
    requested = [f"PERSONA#{p}" for p in meta.get("personas") or []] or list(rows)
    for item_type in set(requested) | set(rows):
        if rows.get(item_type, {}).get("status") not in FINISHED:
            print(f"[Finalize] job={job_id} {item_type} did not finish, marking FAILED")
            rows[item_type] = mark_failed(table, job_id, item_type)
    personas = [rows[item_type] for item_type in requested]
    completed = [p for p in personas if p.get("status") == "COMPLETED"]
    scores = [float(p["uxScore"]) for p in completed if p.get("uxScore") is not None]

    avg_score = Decimal(str(round(sum(scores) / len(scores), 1))) if scores else Decimal("0")
    final_status = "COMPLETED" if completed else "FAILED"
    now = datetime.now(timezone.utc).isoformat()

    table.update_item(
        Key={"jobId": job_id, "itemType": "METADATA"},
        UpdateExpression="SET #s = :status, overallUxScore = :score, completedPersonas = :cnt, completedAt = :now",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":status": final_status,
            ":score": avg_score,
            ":cnt": len(completed),
            ":now": now,
        },
    )

    persona_lines = []
    for p in sorted(personas, key=lambda x: str(x.get("itemType", ""))):
        pid = str(p.get("itemType", "")).replace("PERSONA#", "")
        p_status = p.get("status", "UNKNOWN")
        p_score = p.get("uxScore", "N/A")
        persona_lines.append(f"- {pid}: {p_status} (UX Score: {p_score})")

    breakdown = "\n".join(persona_lines) if persona_lines else "- No persona results recorded"
    target_url = meta.get("url", "N/A")
    goal = meta.get("goal", "N/A")

    subject = f"[CloudNine UX] Audit {final_status}: {job_id} (Score: {avg_score}/100)"[:95]
    message = (
        f"CloudNine UX Audit Summary\n"
        f"==========================\n"
        f"Job ID: {job_id}\n"
        f"Status: {final_status}\n"
        f"Overall UX Score: {avg_score} / 100\n"
        f"Completed Personas: {len(completed)} / {len(personas)}\n"
        f"Target URL: {target_url}\n"
        f"Goal: {goal}\n\n"
        f"Persona Breakdown:\n"
        f"{breakdown}\n\n"
        f"Open Full Friction Report & Session Recordings:\n"
        f"{FRONTEND_URL}\n"
    )

    print(f"[Finalize] job={job_id} status={final_status} avgScore={avg_score} completed={len(completed)}")
    return {
        "jobId": job_id,
        "status": final_status,
        "overallUxScore": float(avg_score),
        "completedPersonas": len(completed),
        "notificationSubject": subject,
        "notificationMessage": message,
    }