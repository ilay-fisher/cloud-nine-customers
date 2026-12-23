# Features: F02 Ownership/Admin check, F07 Sync delete DynamoDB & S3
import json
import os
import re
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


def _delete_s3_prefix(bucket: str, prefix: str) -> int:
    deleted = 0
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if objs:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objs})
            deleted += len(objs)
    return deleted


def lambda_handler(event, context):
    method = event.get("httpMethod") or (event.get("requestContext") or {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return {"statusCode": 200, "headers": CORS_HEADERS, "body": ""}

    user_id, is_admin = extract_auth_context(event)
    if not user_id:
        return {"statusCode": 401, "headers": CORS_HEADERS, "body": json.dumps({"error": "Unauthorized"})}

    path_params = event.get("pathParameters") or {}
    job_id = (path_params.get("jobId") or "").strip()
    if not job_id or not re.fullmatch(r"[A-Za-z0-9_\-]+", job_id):
        return {"statusCode": 400, "headers": CORS_HEADERS, "body": json.dumps({"error": "Invalid or missing jobId"})}

    table = dynamodb.Table(TABLE_NAME)
    items = []
    resp = table.query(KeyConditionExpression=Key("jobId").eq(job_id))
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.query(KeyConditionExpression=Key("jobId").eq(job_id), ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))

    if not items:
        return {"statusCode": 404, "headers": CORS_HEADERS, "body": json.dumps({"error": f"Job {job_id} not found"})}

    metadata = next((i for i in items if i.get("itemType") == "METADATA"), {})
    owner_id = metadata.get("userId")
    if not is_admin and owner_id and owner_id != user_id:
        return {"statusCode": 403, "headers": CORS_HEADERS, "body": json.dumps({"error": "Forbidden: job belongs to another user"})}

    with table.batch_writer() as batch:
        for item in items:
            batch.delete_item(Key={"jobId": item["jobId"], "itemType": item["itemType"]})

    deleted_s3 = _delete_s3_prefix(REPORTS_BUCKET, f"reports/{job_id}/")
    deleted_s3 += _delete_s3_prefix(REPORTS_BUCKET, f"jobs/{job_id}/")

    return {
        "statusCode": 200,
        "headers": CORS_HEADERS,
        "body": json.dumps({"deleted": True, "jobId": job_id, "deletedDbItems": len(items), "deletedS3Objects": deleted_s3}),
    }