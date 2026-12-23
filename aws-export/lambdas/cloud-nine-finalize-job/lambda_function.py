# Features: F09 Compute final UX score & prepare SNS email summary
import os
from datetime import datetime, timezone
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
TABLE_NAME = os.environ["TABLE_NAME"]
FRONTEND_URL = os.environ.get(
    "FRONTEND_URL",
    "http://cloud-nine-frontend-tti-2026.s3-website-us-east-1.amazonaws.com",
)


def lambda_handler(event, context):
    job_id = event.get("jobId")
    if not job_id:
        raise ValueError("jobId is required")

    table = dynamodb.Table(TABLE_NAME)
    result = table.query(KeyConditionExpression=Key("jobId").eq(job_id))
    items = result.get("Items", [])

    meta = next((i for i in items if i.get("itemType") == "METADATA"), {})
    personas = [
        item for item in items
        if str(item.get("itemType", "")).startswith("PERSONA#")
    ]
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