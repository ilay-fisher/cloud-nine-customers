# Features: F02 Ownership/Admin check, F06 Fetch report & S3 artifacts
import json
import os
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
s3 = boto3.client("s3", region_name="us-east-1")

TABLE_NAME = os.environ["TABLE_NAME"]
REPORTS_BUCKET = os.environ["REPORTS_BUCKET"]

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "OPTIONS,POST,GET,DELETE",
}


def decimal_default(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    raise TypeError


def extract_auth_context(event):
    req_ctx = event.get("requestContext") or {}
    authorizer = req_ctx.get("authorizer") or {}
    jwt_ctx = authorizer.get("jwt") or {}
    claims = authorizer.get("claims") or jwt_ctx.get("claims") or {}
    user_id = claims.get("sub")
    groups_raw = claims.get("cognito:groups") or []
    if isinstance(groups_raw, str):
        groups = [g.strip() for g in groups_raw.strip("[]").split(",") if g.strip()]
    elif isinstance(groups_raw, list):
        groups = [str(g).strip() for g in groups_raw]
    else:
        groups = []
    is_admin = any(g.lower() in ("admins", "admin") for g in groups)
    return user_id, is_admin


def attach_presigned_urls(report_data):
    if not isinstance(report_data, dict):
        return report_data
    video_key = report_data.get("videoKey")
    if video_key:
        report_data["videoUrl"] = s3.generate_presigned_url(
            "get_object", Params={"Bucket": REPORTS_BUCKET, "Key": video_key}, ExpiresIn=3600
        )
    for step in report_data.get("steps") or []:
        if isinstance(step, dict) and step.get("screenshotKey"):
            step["screenshotUrl"] = s3.generate_presigned_url(
                "get_object", Params={"Bucket": REPORTS_BUCKET, "Key": step["screenshotKey"]}, ExpiresIn=3600
            )
    return report_data

def lambda_handler(event, context):
    method = event.get("httpMethod") or (event.get("requestContext") or {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return {"statusCode": 200, "headers": CORS_HEADERS, "body": ""}

    user_id, is_admin = extract_auth_context(event)
    if not user_id:
        return {"statusCode": 401, "headers": CORS_HEADERS, "body": json.dumps({"error": "Unauthorized"})}

    path_params = event.get("pathParameters") or {}
    job_id = path_params.get("jobId")
    if not job_id:
        return {"statusCode": 400, "headers": CORS_HEADERS, "body": json.dumps({"error": "Missing jobId path parameter"})}

    table = dynamodb.Table(TABLE_NAME)
    resp = table.query(KeyConditionExpression=Key("jobId").eq(job_id))
    items = resp.get("Items", [])
    if not items:
        return {"statusCode": 404, "headers": CORS_HEADERS, "body": json.dumps({"error": f"Job {job_id} not found"})}

    metadata = next((i for i in items if i.get("itemType") == "METADATA"), {})
    owner_id = metadata.get("userId")
    if not is_admin and owner_id and owner_id != user_id:
        return {"statusCode": 403, "headers": CORS_HEADERS, "body": json.dumps({"error": "Forbidden: job belongs to another user"})}

    persona_rows = [i for i in items if str(i.get("itemType", "")).startswith("PERSONA#")]
    reports = []
    for row in persona_rows:
        persona_id = row["itemType"].split("#", 1)[1]
        report_data = None
        for prefix in ("reports", "jobs"):
            key = f"{prefix}/{job_id}/{persona_id}/report.json"
            try:
                obj = s3.get_object(Bucket=REPORTS_BUCKET, Key=key)
                report_data = json.loads(obj["Body"].read().decode("utf-8"))
                break
            except s3.exceptions.NoSuchKey:
                continue  # not written yet, or stored under the other prefix
            except Exception as exc:  # one unreadable report must not hide the others
                print(f"[GetJob] report not read: job={job_id} persona={persona_id} key={key} error={exc}")
        if report_data:
            reports.append(attach_presigned_urls(report_data))

    payload = {
        "jobId": job_id,
        "status": metadata.get("status", "RUNNING"),
        "url": metadata.get("url"),
        "goal": metadata.get("goal"),
        "viewport": metadata.get("viewport"),
        "overallUxScore": metadata.get("overallUxScore"),
        "createdAt": metadata.get("createdAt"),
        "completedAt": metadata.get("completedAt"),
        "reports": reports,
    }
    return {"statusCode": 200, "headers": CORS_HEADERS, "body": json.dumps(payload, default=decimal_default)}