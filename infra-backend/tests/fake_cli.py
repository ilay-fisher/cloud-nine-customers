"""Fake `aws`, `docker`, `npm` and `df` for the script tests. Nothing here reaches a network.

Usage: fake_cli.py <tool> <args...>. State lives in FAKE_STATE_DIR: calls.jsonl records every call
(with the content of any file:// argument), world.json remembers what was "created", so a rerun
behaves like a second run on the same account. Behaves like real S3 on one point that matters: a public
bucket policy is rejected while the bucket's public access block has BlockPublicPolicy=true.
"""
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

STATE = Path(os.environ["FAKE_STATE_DIR"])
ACCOUNT = "123456789012"


def fail(message, code=254):
    print(message, file=sys.stderr)
    sys.exit(code)


def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args else default


def file_args(args):
    out = {}
    for a in args:
        if a.startswith("file://"):
            path = Path(a[len("file://"):])
            out[a] = path.read_text(encoding="utf-8-sig") if path.is_file() else None
        elif a.startswith("fileb://") and not Path(a[len("fileb://"):]).is_file():
            fail(f"Error parsing parameter: no such file {a}", 252)
    return out


def file_json(args, name):
    return json.loads(file_args(args)[opt(args, name)])


def aws(args, world):
    scenario = json.loads(os.environ.get("FAKE_SCENARIO") or "{}")
    service, op = args[0], args[1]
    command = f"{service} {op}"
    for failing, message in scenario.get("fail", {}).items():
        if failing == command:
            # echo the arguments, as the real CLI does in some parameter errors
            fail(f"An error occurred: {message} [{' '.join(args)}]")
    if command in scenario.get("warn", []):
        print("PythonDeprecationWarning: this is only a warning on stderr", file=sys.stderr)
    if command in scenario.get("responses", {}):
        answer = scenario["responses"][command]
        if isinstance(answer, dict) and "by" in answer:
            answer = answer["map"].get(opt(args, answer["by"]))
            if answer is None:
                fail("An error occurred (404) when calling the HeadObject operation: Not Found")
        return answer

    made = world.setdefault("made", {})
    if command == "sts get-caller-identity":
        return ACCOUNT
    if command == "ec2 describe-vpcs":
        return "vpc-fake"
    if command == "ec2 describe-subnets":
        return ["subnet-fake-a", "subnet-fake-b"]
    if command == "ec2 describe-security-groups":
        return "sg-fake"
    if command == "dynamodb describe-table":
        if "table" in made:
            return made["table"]
        fail("An error occurred (ResourceNotFoundException): Requested resource not found")
    if command == "dynamodb create-table":
        made["table"] = opt(args, "--table-name")
        return {}
    if service == "s3api":
        bucket = world.setdefault("buckets", {}).setdefault(opt(args, "--bucket"), {})
        if op == "put-public-access-block":
            pairs = opt(args, "--public-access-block-configuration").split(",")
            bucket["pab"] = {k: v == "true" for k, v in (p.split("=") for p in pairs)}
        elif op == "put-bucket-policy":
            if bucket.get("pab", {}).get("BlockPublicPolicy"):
                fail("An error occurred (AccessDenied) when calling the PutBucketPolicy operation: "
                     "public policies are blocked by the BlockPublicPolicy setting")
            bucket["policy"] = file_json(args, "--policy")
        elif op == "delete-bucket-policy":
            bucket.pop("policy", None)
        return {}
    if command == "sns create-topic":
        return f"arn:aws:sns:us-east-1:{ACCOUNT}:cloud-nine-notifications"
    if command == "cognito-idp list-user-pools":
        return made.get("pool", "None")
    if command == "cognito-idp create-user-pool":
        made["pool"] = "us-east-1_fakepool"
        return made["pool"]
    if command == "cognito-idp list-user-pool-clients":
        return made.get("client", "None")
    if command == "cognito-idp create-user-pool-client":
        made["client"] = "fakeclientid"
        return made["client"]
    if command == "apigatewayv2 create-route":
        routes = made.setdefault("routes", {})
        key = opt(args, "--route-key")
        if key in routes:
            fail("An error occurred (ConflictException) when calling the CreateRoute operation: "
                 f"Route with key {key} already exists for this API")
        routes[key] = opt(args, "--target")
        return {}
    if command == "apigatewayv2 get-routes":
        return {"Items": [{"RouteKey": k, "Target": t} for k, t in made.get("routes", {}).items()]}
    if command in ("lambda add-permission", "apigatewayv2 create-stage"):
        key = command + " " + (opt(args, "--function-name") or "")
        if key in made:
            fail("An error occurred (ResourceConflictException) when calling the AddPermission operation: "
                 "The statement id (apigw-fakeapi) provided already exists." if op == "add-permission" else
                 "An error occurred (ConflictException) when calling the CreateStage operation: "
                 "Stage already exists")
        made[key] = True
        return {}
    if command in ("cognito-idp create-group", "cognito-idp admin-create-user", "ecr create-repository",
                   "logs create-log-group"):
        key = command + " " + " ".join(a for a in args[2:] if not a.startswith(("file", "integrations/")))
        if key in made:
            fail(f"An error occurred (AlreadyExists) when calling {op}")
        made[key] = True
        return {}
    if command == "ecr get-login-password":
        return "fake-ecr-token"
    if command == "lambda get-function":
        name = opt(args, "--function-name")
        if name not in made.get("lambdas", []):
            fail("An error occurred (ResourceNotFoundException): Function not found")
        arn = f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:{name}"
        return arn if "FunctionArn" in opt(args, "--query") else name
    if command == "lambda create-function":
        made.setdefault("lambdas", []).append(opt(args, "--function-name"))
        return {}
    if command == "stepfunctions list-state-machines":
        return made.get("sfn", "None")
    if command == "stepfunctions create-state-machine":
        made["sfn"] = f"arn:aws:states:us-east-1:{ACCOUNT}:stateMachine:cloud-nine-orchestrator"
        return made["sfn"]
    if command == "apigatewayv2 get-apis":
        return made.get("api", "None")
    if command == "apigatewayv2 create-api":
        made["api"] = "fakeapi"
        return made["api"]
    if command == "apigatewayv2 get-api":
        return "https://fakeapi.execute-api.us-east-1.amazonaws.com"
    if command == "apigatewayv2 get-authorizers":
        return made.get("authorizer", "None")
    if command == "apigatewayv2 create-authorizer":
        made["authorizer"] = "fakeauth"
        return made["authorizer"]
    if command == "apigatewayv2 create-integration":
        made["integrations"] = made.get("integrations", 0) + 1
        return f"int{made['integrations']}"
    if command == "s3 sync" and not Path(args[2]).is_dir():
        fail(f"The user-provided path {args[2]} does not exist.", 255)
    return {}


def main():
    tool, args = sys.argv[1], sys.argv[2:]
    world_path = STATE / "world.json"
    world = json.loads(world_path.read_text()) if world_path.is_file() else {}
    record = {"tool": tool, "args": args, "cwd": os.getcwd(), "files": file_args(args) if tool == "aws" else {}}
    zips = {a: zipfile.ZipFile(a[len("fileb://"):]).namelist() for a in args if a.startswith("fileb://")}
    record["zips"] = zips
    # where those files lived and who could reach that directory, noted while it still exists
    parents = {Path(a.split("://", 1)[1]).parent for a in args if a.startswith(("file://", "fileb://"))}
    record["dirs"] = {str(p): stat.S_IMODE(p.stat().st_mode) for p in parents}
    with (STATE / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(record) + "\n")

    if tool == "aws":
        try:
            answer = aws(args, world)
        finally:
            world_path.write_text(json.dumps(world))
        if isinstance(answer, str):
            print(answer)
        elif answer != {}:
            print(json.dumps(answer, indent=4))
        return
    if tool in os.environ.get("FAKE_FAIL_TOOLS", "").split(","):
        fail(f"{tool} failed", 1)
    if tool == "docker":
        if args[0] == "login":
            sys.stdin.read()
        command = " ".join(args[:2]) if args[0] == "buildx" else args[0]
        failing = json.loads(os.environ.get("FAKE_SCENARIO") or "{}").get("fail", {})
        if f"docker {command}" in failing:
            fail(failing[f"docker {command}"], 1)
        print(f"{command}: progress goes to stderr", file=sys.stderr)
        if command == "info":
            print(os.environ.get("FAKE_DOCKER_ROOT", "/no/such/docker/root"))
    if tool == "df":
        print("Filesystem 1024-blocks Used Available Capacity Mounted on")
        print(f"overlay 16000000 1 {os.environ.get('FAKE_DF_KB', '100000000')} 1% /")
    if tool == "npm" and args[:2] == ["run", "build"]:
        Path("dist").mkdir(exist_ok=True)
        Path("dist/index.html").write_text("<html></html>")


if __name__ == "__main__":
    main()
