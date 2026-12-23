# Features: F02 RBAC filter, F05 Personal history, F08 Admin all-users view
import json
import os
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
TABLE_NAME = os.environ["TABLE_NAME"]

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "OPTIONS,POST,GET,DELETE",
}


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def extract_auth_context(event):
    req_ctx = event.get("requestContext") or {}
    authorizer = req_ctx.get("authorizer") or {}
    jwt_ctx = authorizer.get("jwt") or {}
    claims = authorizer.get("claims") or jwt_ctx.get("claims") or {}

    user_id = claims.get("sub")
    groups_raw = claims.get("cognito:groups") or jwt_ctx.get("scopes") or []
    if isinstance(groups_raw, str):
        groups = [g.strip() for g in groups_raw.strip("[]").split(",") if g.strip()]
    elif isinstance(groups_raw, list):
        groups = [str(g).strip() for g in groups_raw]
    else:
        groups = []

    is_admin = any(g.lower() in ("admins", "admin") for g in groups)
    return user_id, is_admin, groups


def lambda_handler(event, context):
    method = event.get("httpMethod") or (event.get("requestContext") or {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return {"statusCode": 200, "headers": CORS_HEADERS, "body": ""}

    try:
        user_id, is_admin, groups = extract_auth_context(event)
        if not user_id:
            return {
                "statusCode": 401,
                "headers": CORS_HEADERS,
                "body": json.dumps({"error": "Unauthorized"}),
            }

        query_params = event.get("queryStringParameters") or {}
        scope = (query_params.get("scope") or "").lower()
        view_all = is_admin and scope != "mine"

        table = dynamodb.Table(TABLE_NAME)
        filter_expr = Attr("itemType").eq("METADATA") if view_all else (Attr("itemType").eq("METADATA") & Attr("userId").eq(user_id))

        items = []
        scan_kwargs = {"FilterExpression": filter_expr}
        while True:
            result = table.scan(**scan_kwargs)
            items.extend(result.get("Items", []))
            last_key = result.get("LastEvaluatedKey")
            if not last_key:
                break
            scan_kwargs["ExclusiveStartKey"] = last_key

        items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)

        return {
            "statusCode": 200,
            "headers": CORS_HEADERS,
            "body": json.dumps(
                {
                    "jobs": items,
                    "role": "admin" if is_admin else "user",
                    "isAdmin": is_admin,
                    "groups": groups,
                },
                cls=DecimalEncoder,
                ensure_ascii=False,
            ),
        }
    except Exception as e:
        print(f"Error listing jobs: {e}")
        return {
            "statusCode": 500,
            "headers": CORS_HEADERS,
            "body": json.dumps({"error": str(e)}),
        }