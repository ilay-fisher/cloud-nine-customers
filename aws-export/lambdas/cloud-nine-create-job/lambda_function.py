# Features: F03 Create job & input validation, F04 Trigger Step Functions
import ipaddress
import json
import os
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse
import boto3

dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
sfn = boto3.client("stepfunctions", region_name="us-east-1")

TABLE_NAME = os.environ["TABLE_NAME"]
STATE_MACHINE_ARN = os.environ["STATE_MACHINE_ARN"]
ALLOWED_VIEWPORTS = {"desktop", "mobile"}
ALLOWED_PERSONAS = {"non_tech_user", "impatient_mobile_shopper", "skeptical_buyer", "bargain_hunter"}

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "OPTIONS,POST,GET,DELETE",
}


def resp(code, payload):
    return {"statusCode": code, "headers": CORS_HEADERS, "body": json.dumps(payload)}


def extract_claims(event):
    auth = (event.get("requestContext") or {}).get("authorizer") or {}
    return auth.get("claims") or (auth.get("jwt") or {}).get("claims") or {}


def validate_url(url):
    if not isinstance(url, str) or not url.strip():
        return None, "Missing required field: url"
    clean = url.strip()
    if len(clean) > 2048:
        return None, "URL is too long (max 2048 characters)"
    parsed = urlparse(clean)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        return None, "URL must be a valid http:// or https:// address"
    if host in ("localhost", "0.0.0.0") or host.endswith((".local", ".internal")):
        return None, "Private or local network URLs are not allowed"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return None, "Private or internal IP addresses are not allowed"
    except ValueError:
        if "." not in host:
            return None, "URL must include a valid public domain"
    return clean, None


def lambda_handler(event, context):
    method = event.get("httpMethod") or (event.get("requestContext") or {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return {"statusCode": 200, "headers": CORS_HEADERS, "body": ""}

    claims = extract_claims(event)
    user_id = claims.get("sub")
    if not user_id:
        return resp(401, {"error": "Unauthorized"})

    try:
        raw_body = event.get("body") or "{}"
        body = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
        if not isinstance(body, dict):
            return resp(400, {"error": "Request body must be a JSON object"})
    except json.JSONDecodeError:
        return resp(400, {"error": "Invalid JSON payload"})

    url, err = validate_url(body.get("url"))
    if err:
        return resp(400, {"error": err})

    goal = body.get("goal")
    if not isinstance(goal, str) or not (5 <= len(goal.strip()) <= 500):
        return resp(400, {"error": "Field 'goal' must be between 5 and 500 characters"})
    goal = goal.strip()

    viewport = str(body.get("viewport") or "desktop").strip().lower()
    if viewport not in ALLOWED_VIEWPORTS:
        return resp(400, {"error": "Field 'viewport' must be 'desktop' or 'mobile'"})

    raw_personas = body.get("personas")
    if not isinstance(raw_personas, list) or len(raw_personas) == 0:
        return resp(400, {"error": "At least one persona must be selected"})
    personas = []
    for p in raw_personas:
        pid = p["id"] if isinstance(p, dict) and "id" in p else str(p)
        if pid not in ALLOWED_PERSONAS:
            return resp(400, {"error": f"Invalid persona: {pid}"})
        if pid not in personas:
            personas.append(pid)

    try:
        job_id = f"job-{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        table = dynamodb.Table(TABLE_NAME)
        table.put_item(Item={
            "jobId": job_id, "itemType": "METADATA", "userId": user_id,
            "userEmail": claims.get("email", ""), "url": url, "goal": goal,
            "viewport": viewport, "personas": personas, "status": "RUNNING", "createdAt": now,
        })
        sfn.start_execution(
            stateMachineArn=STATE_MACHINE_ARN,
            name=f"{job_id}-{uuid.uuid4().hex[:6]}",
            input=json.dumps({"jobId": job_id, "url": url, "goal": goal, "viewport": viewport, "personas": personas}),
        )
        return resp(201, {"jobId": job_id, "status": "RUNNING", "personas": personas, "createdAt": now})
    except Exception as exc:
        print(f"[CreateJob] Error: {exc}")
        return resp(500, {"error": "Internal server error while starting audit"})