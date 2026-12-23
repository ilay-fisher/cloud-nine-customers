"""deploy.ps1 against fake aws/docker/npm: parsing, a clean install, a rerun, and Invoke-Aws."""
import json
import os
import re
from pathlib import Path

import pytest

from conftest import REPO

ARGS = ["-GeminiApiKey", "test-gemini-key-000", "-AdminPassword", "Test-Admin-Pass-1!",
        "-UserPassword", "Test-User-Pass-2!", "-NotificationEmail", "team@example.com"]
SECRETS = [ARGS[1], ARGS[3], ARGS[5]]
ACCOUNT = "123456789012"
REPORTS, FRONTEND, DEMO = (f"cloud-nine-{n}-{ACCOUNT}" for n in ("reports", "frontend", "demo"))
IMAGE = f"{ACCOUNT}.dkr.ecr.us-east-1.amazonaws.com/cloud-nine-worker:latest"
MOCK_ARGS = ["-LlmProvider", "mock", "-AdminPassword", ARGS[3], "-UserPassword", ARGS[5]]


@pytest.mark.parametrize("script", sorted(p.name for p in (REPO / "infra-backend").glob("*.ps1")))
def test_script_parses(sandbox, script):
    path = sandbox.repo / "infra-backend" / script
    result = sandbox.run("-Command", "$errors = $null; [void][System.Management.Automation.Language.Parser]::"
                         f"ParseFile('{path}', [ref]$null, [ref]$errors); "
                         "$errors | ForEach-Object { \"$($_.Extent.StartLineNumber): $($_.Message)\" }")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def deploy(sandbox):
    # a warning on stderr must not abort the script or leak into the values it reads
    scenario = {"warn": ["sts get-caller-identity", "cognito-idp list-user-pools", "sns create-topic"]}
    result = sandbox.script("deploy.ps1", *ARGS, scenario=scenario)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "Deployed Successfully" in result.stdout, output
    for secret in SECRETS:
        assert secret not in output
    return output


def one(calls, *prefix):
    found = [c for c in calls if c["args"][:2] == list(prefix)]
    assert found, f"no call: {prefix}"
    return found[-1]


def json_arg(call, flag):
    name = call["args"][call["args"].index(flag) + 1]
    return json.loads(call["files"][name])


def commands(calls, *prefix):
    return [c for c in calls if c["args"][:2] == list(prefix)]


def value(call, flag):
    return call["args"][call["args"].index(flag) + 1]


def docker_commands(sandbox):
    return [" ".join(c["args"][:2]) if c["args"][0] == "buildx" else c["args"][0] for c in sandbox.calls("docker")]


def check_image_build(sandbox):
    assert docker_commands(sandbox) == ["info", "buildx version", "login", "buildx create", "buildx build",
                                        "buildx rm"]
    calls = sandbox.calls("docker")
    (create,), (build,), (remove,) = (commands(calls, "buildx", op) for op in ("create", "build", "rm"))
    builder = value(create, "--name")
    assert builder.startswith("cloud-nine-builder-")
    assert value(create, "--driver") == "docker-container"
    assert "--use" not in create["args"]  # the user's default builder stays what it was
    assert value(build, "--builder") == builder and remove["args"][2:] == [builder]
    assert value(build, "--platform") == "linux/amd64"  # the Fargate task is x86_64
    assert value(build, "--tag") == IMAGE
    assert "--provenance=false" in build["args"] and "--push" in build["args"]
    assert Path(build["cwd"]).name == "worker" and build["args"][-1] == "."
    return builder


def check_task_definition(sandbox):
    calls = sandbox.calls()
    task = json_arg(one(calls, "ecs", "register-task-definition"), "--cli-input-json")
    (container,) = task["containerDefinitions"]
    env = {e["name"]: e["value"] for e in container["environment"]}
    assert env == {"S3_BUCKET": REPORTS, "JOBS_TABLE": "CloudNineJobs", "LLM_PROVIDER": "gemini",
                   "GEMINI_MODEL": "gemini-3.5-flash-lite"}
    assert container["secrets"] == [{
        "name": "GEMINI_API_KEY",
        "valueFrom": f"arn:aws:ssm:us-east-1:{ACCOUNT}:parameter/cloud-nine/gemini-api-key"}]
    assert "test-gemini-key-000" not in json.dumps(task)
    assert container["logConfiguration"]["options"]["awslogs-group"] == "/ecs/cloud-nine-worker-task"
    order = [c["args"][:2] for c in calls]
    assert order.index(["ssm", "put-parameter"]) < order.index(["ecs", "register-task-definition"])


def check_buckets(sandbox):
    buckets = sandbox.world()["buckets"]
    assert all(buckets[REPORTS]["pab"].values()) and len(buckets[REPORTS]["pab"]) == 4
    assert "policy" not in buckets[REPORTS]
    for site in (FRONTEND, DEMO):
        assert buckets[site]["pab"]["BlockPublicPolicy"] is False
        assert buckets[site]["pab"]["RestrictPublicBuckets"] is False
        assert buckets[site]["policy"]["Statement"][0]["Resource"] == f"arn:aws:s3:::{site}/*"


def normalise(definition):
    """Removes what differs between accounts, leaving the shape of the state machine."""
    worker = definition["States"]["RunPersonasInParallel"]["ItemProcessor"]["States"]["RunPersonaWorker"]
    params = worker["Parameters"]
    assert isinstance(params["NetworkConfiguration"]["AwsvpcConfiguration"]["Subnets"], list)
    params["Cluster"] = params["Cluster"].split(":")[-1]
    params["NetworkConfiguration"]["AwsvpcConfiguration"].update(Subnets=[], SecurityGroups=[])
    finalize = definition["States"]["FinalizeJob"]["Parameters"]
    assert finalize["FunctionName"].split(":")[-1] == "cloud-nine-finalize-job"
    finalize["FunctionName"] = "finalize"
    notify = definition["States"]["NotifyCompletion"]["Parameters"]
    notify["TopicArn"] = notify["TopicArn"].split(":")[-1]
    return definition


def test_clean_account_then_rerun(sandbox):
    deploy(sandbox)
    check_task_definition(sandbox)
    check_buckets(sandbox)

    calls = sandbox.calls()
    create = one(calls, "stepfunctions", "create-state-machine")
    generated = json_arg(create, "--definition")
    exported = json.loads((REPO / "aws-export" / "step-functions-definition.json").read_text("utf-8-sig"))
    selector = generated["States"]["RunPersonasInParallel"]["ItemSelector"]
    assert selector["personaId.$"] == "$$.Map.Item.Value"
    assert normalise(generated) == normalise(exported)

    exported_task = json.loads((REPO / "aws-export" / "ecs-task-definition.json").read_text("utf-8-sig"))
    task = json_arg(one(calls, "ecs", "register-task-definition"), "--cli-input-json")
    (mine,), (theirs,) = task["containerDefinitions"], exported_task["containerDefinitions"]
    assert mine["logConfiguration"]["options"] == {
        k: v for k, v in theirs["logConfiguration"]["options"].items()}
    assert {e["name"] for e in mine["environment"]} == {e["name"] for e in theirs["environment"]}
    assert [s["name"] for s in mine["secrets"]] == [s["name"] for s in theirs["secrets"]]
    assert (task["cpu"], task["memory"]) == (exported_task["cpu"], exported_task["memory"])

    env = (sandbox.repo / "frontend" / ".env").read_text("utf-8")
    assert [line.split("=")[0] for line in env.split()] == [
        "VITE_API_URL", "VITE_AWS_REGION", "VITE_USER_POOL_ID", "VITE_USER_POOL_CLIENT_ID", "VITE_DEMO_URL"]
    assert len([c for c in calls if c["args"][:2] == ["lambda", "create-function"]]) == 5
    check_image_build(sandbox)
    assert len(commands(calls, "apigatewayv2", "create-integration")) == 4
    assert len(commands(calls, "apigatewayv2", "create-route")) == 4
    first_routes = sandbox.world()["made"]["routes"]
    assert [c["args"] for c in sandbox.calls("npm")] == [["install"], ["run", "build"]] * 2
    for create in (c for c in calls if c["args"][:2] == ["lambda", "create-function"]):
        (names,) = create["zips"].values()
        assert "lambda_function.py" in names  # at the zip root, where the handler setting expects it
    assert {c["args"][3] for c in calls if c["args"][:2] == ["s3", "sync"]} == {
        f"s3://{DEMO}", f"s3://{FRONTEND}"}

    # second run on the same account, whose reports bucket still has an old public policy
    world = sandbox.world()
    world["buckets"][REPORTS]["policy"] = {"Statement": [{"Principal": "*"}]}
    (sandbox.state / "world.json").write_text(json.dumps(world))
    (sandbox.state / "calls.jsonl").unlink()

    deploy(sandbox)
    check_task_definition(sandbox)
    check_buckets(sandbox)
    rerun = sandbox.calls()
    assert len([c for c in rerun if c["args"][:2] == ["lambda", "update-function-code"]]) == 5
    one(rerun, "stepfunctions", "update-state-machine")
    made = [c["args"][1] for c in rerun if c["args"][1] in
            ("create-table", "create-user-pool", "create-api", "create-state-machine", "create-function")]
    assert made == []
    # the existing routes keep their integrations: nothing new, nothing deleted
    assert commands(rerun, "apigatewayv2", "create-integration") == []
    assert commands(rerun, "apigatewayv2", "create-route") == []
    assert not [c for c in rerun if c["args"][0] == "apigatewayv2" and c["args"][1].startswith("delete")]
    assert sandbox.world()["made"]["routes"] == first_routes


@pytest.mark.parametrize("tool", ["npm", "docker"])
def test_failed_build_stops_the_deploy(sandbox, tool):
    result = sandbox.script("deploy.ps1", *ARGS, env={"FAKE_FAIL_TOOLS": tool})
    assert result.returncode != 0
    assert "Deployed Successfully" not in result.stdout
    assert sandbox.calls(tool), result.stdout + result.stderr  # it got as far as the failing tool
    assert not [c for c in sandbox.calls() if c["args"][:2] == ["s3", "sync"]]


def test_mock_provider_needs_no_key(sandbox):
    args = ["-LlmProvider", "mock", "-AdminPassword", ARGS[3], "-UserPassword", ARGS[5]]
    for _ in range(2):
        result = sandbox.script("deploy.ps1", *args)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "Deployed Successfully" in result.stdout
    calls = sandbox.calls()
    assert not [c for c in calls if c["args"][0] == "ssm"]
    task = json_arg(one(calls, "ecs", "register-task-definition"), "--cli-input-json")
    (container,) = task["containerDefinitions"]
    assert "secrets" not in container
    assert {"name": "LLM_PROVIDER", "value": "mock"} in container["environment"]


def not_deployed(sandbox, result):
    assert result.returncode != 0, result.stdout + result.stderr
    assert "Deployed Successfully" not in result.stdout
    assert not commands(sandbox.calls(), "ecs", "register-task-definition")
    assert not commands(sandbox.calls(), "s3", "sync")


def flat(result):
    """The output on one line without colour codes: PowerShell wraps long error messages."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout + result.stderr)
    return " ".join(re.sub(r"(?m)^[ \t]*\|[ \t]?", "", text).split())


@pytest.mark.parametrize("command,message", [
    ("info", "Docker is not running"),
    ("buildx version", "docker buildx is required"),
])
def test_docker_preflight_stops_before_any_aws_call(sandbox, command, message):
    result = sandbox.script("deploy.ps1", *MOCK_ARGS, scenario={"fail": {f"docker {command}": "no"}})
    not_deployed(sandbox, result)
    assert message in flat(result)
    assert sandbox.calls() == []


@pytest.mark.parametrize("command,message", [
    ("login", "Docker login failed"),
    ("buildx create", "Could not create the buildx builder"),
    ("buildx build", "Docker build or push failed"),
])
def test_failed_docker_command_stops_the_deploy(sandbox, command, message):
    result = sandbox.script("deploy.ps1", *MOCK_ARGS,
                            scenario={"fail": {f"docker {command}": "ResourceExhausted"}})
    not_deployed(sandbox, result)
    assert message in flat(result)
    ran = docker_commands(sandbox)
    assert command in ran and "prune" not in " ".join(ran)
    # the builder is removed when, and only when, this run created it
    assert ("buildx rm" in ran) == (command == "buildx build")
    if command == "buildx build":
        assert "no space left" in flat(result)


def test_builder_that_cannot_be_removed_is_only_a_warning(sandbox):
    result = sandbox.script("deploy.ps1", *MOCK_ARGS, scenario={"fail": {"docker buildx rm": "busy"}})
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Deployed Successfully" in result.stdout
    assert "docker buildx rm cloud-nine-builder-" in flat(result)


def test_each_run_uses_its_own_builder(sandbox):
    names = []
    for _ in range(2):
        result = sandbox.script("deploy.ps1", *MOCK_ARGS)
        assert result.returncode == 0, result.stdout + result.stderr
        names.append(check_image_build(sandbox))
        (sandbox.state / "calls.jsonl").unlink()
    assert names[0] != names[1]


def test_skip_docker_needs_no_docker(sandbox):
    result = sandbox.script("deploy.ps1", *MOCK_ARGS, "-SkipDocker")
    assert result.returncode == 0, result.stdout + result.stderr
    assert sandbox.calls("docker") == []


@pytest.mark.skipif(os.name == "nt", reason="Docker's data is inside a VM on Windows")
def test_low_disk_space_stops_before_any_aws_call(sandbox):
    env = {"FAKE_DOCKER_ROOT": str(sandbox.tmp), "FAKE_DF_KB": str(2 * 1024 * 1024)}
    result = sandbox.script("deploy.ps1", *MOCK_ARGS, env=env)
    not_deployed(sandbox, result)
    assert "2.0 GB free" in flat(result) and "-SkipDocker" in flat(result)
    assert sandbox.calls() == [] and "buildx create" not in docker_commands(sandbox)


@pytest.mark.skipif(os.name == "nt", reason="Docker's data is inside a VM on Windows")
def test_enough_disk_space_deploys(sandbox):
    env = {"FAKE_DOCKER_ROOT": str(sandbox.tmp), "FAKE_DF_KB": str(9 * 1024 * 1024)}
    result = sandbox.script("deploy.ps1", *MOCK_ARGS, env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert sandbox.calls("df")


def test_rerun_recreates_only_a_missing_route(sandbox):
    assert sandbox.script("deploy.ps1", *MOCK_ARGS).returncode == 0
    world = sandbox.world()
    del world["made"]["routes"]["GET /jobs/{jobId}"]
    (sandbox.state / "world.json").write_text(json.dumps(world))
    (sandbox.state / "calls.jsonl").unlink()

    result = sandbox.script("deploy.ps1", *MOCK_ARGS)
    assert result.returncode == 0, result.stdout + result.stderr
    calls = sandbox.calls()
    assert len(commands(calls, "apigatewayv2", "create-integration")) == 1
    (route,) = commands(calls, "apigatewayv2", "create-route")
    assert value(route, "--route-key") == "GET /jobs/{jobId}"
    assert value(route, "--target") == "integrations/int5"


@pytest.mark.parametrize("delete_fails", [False, True])
def test_failed_route_leaves_no_orphan_integration(sandbox, delete_fails):
    fail = {"apigatewayv2 create-route": "(AccessDeniedException) route refused"}
    if delete_fails:
        fail["apigatewayv2 delete-integration"] = "(TooManyRequestsException) slow down"
    result = sandbox.script("deploy.ps1", *MOCK_ARGS, scenario={"fail": fail})
    assert result.returncode != 0
    assert "Deployed Successfully" not in result.stdout
    assert "route refused" in flat(result)  # the original error, also when the cleanup fails
    (delete,) = commands(sandbox.calls(), "apigatewayv2", "delete-integration")
    assert value(delete, "--integration-id") == "int1" and value(delete, "--api-id") == "fakeapi"
    assert ("integration int1" in flat(result)) == delete_fails


TOLERANT = ["ecs create-cluster", "apigatewayv2 create-route", "lambda add-permission", "apigatewayv2 create-stage"]


@pytest.mark.parametrize("command", TOLERANT)
def test_other_errors_stop_the_deploy_with_their_message(sandbox, command):
    result = sandbox.script("deploy.ps1", *MOCK_ARGS,
                            scenario={"fail": {command: "(AccessDeniedException) not allowed here"}})
    assert result.returncode != 0
    assert "Deployed Successfully" not in result.stdout
    assert "AccessDeniedException" in flat(result)


@pytest.mark.parametrize("command", TOLERANT)
def test_already_exists_is_tolerated(sandbox, command):
    result = sandbox.script("deploy.ps1", *MOCK_ARGS,
                            scenario={"fail": {command: "(ConflictException) it already exists"}})
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Deployed Successfully" in result.stdout


def test_gemini_without_key_stops_before_any_aws_call(sandbox):
    result = sandbox.script("deploy.ps1", "-AdminPassword", ARGS[3], "-UserPassword", ARGS[5])
    assert result.returncode != 0
    assert "GeminiApiKey is required" in result.stdout + result.stderr
    assert sandbox.calls() == []


def private_temp_dir(sandbox):
    """The one directory a run used: inside the temp folder, owner-only off Windows."""
    ((directory, mode),) = sandbox.temp_dirs().items()
    assert Path(directory).parent.samefile(sandbox.tmp)
    if os.name != "nt":
        assert mode == 0o700, oct(mode)
    return directory


def test_each_run_uses_its_own_private_temp_dir_and_removes_it(sandbox):
    used = []
    for _ in range(2):
        result = sandbox.script("deploy.ps1", *ARGS)
        assert result.returncode == 0, result.stdout + result.stderr
        used.append(private_temp_dir(sandbox))
        assert sandbox.leftovers() == []
        (sandbox.state / "calls.jsonl").unlink()
    assert used[0] != used[1]


def test_temp_dir_is_removed_when_the_deploy_fails(sandbox):
    result = sandbox.script("deploy.ps1", *ARGS, scenario={"fail": {"apigatewayv2 create-api": "Denied"}})
    assert result.returncode != 0
    private_temp_dir(sandbox)
    assert sandbox.leftovers() == []


def invoke_aws(sandbox, body, scenario):
    """Runs only the Invoke-Aws function of deploy.ps1, taken from its syntax tree."""
    harness = sandbox.tmp / "harness.ps1"
    script = sandbox.repo / "infra-backend" / "deploy.ps1"
    harness.write_text(
        "$ErrorActionPreference = 'Stop'\n"
        f"$ast = [System.Management.Automation.Language.Parser]::ParseFile('{script}', [ref]$null, [ref]$null)\n"
        "$fn = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] "
        "-and $n.Name -eq 'Invoke-Aws' }, $true)\n"
        "Invoke-Expression $fn.Extent.Text\n" + body, encoding="utf-8")
    return sandbox.run("-File", str(harness), scenario=scenario)


def test_ignored_error_is_looked_for_in_the_cli_output_only(sandbox):
    # 'AWS CLI failed' is in the script's own message, not in what the CLI printed
    body = ("try { Invoke-Aws @('lambda','add-permission') -IgnoreError 'AWS CLI failed'; "
            "Write-Output 'swallowed' } catch { Write-Output 'thrown' }\n")
    harness_fail = {"fail": {"lambda add-permission": "(AccessDeniedException) no"}}
    result = invoke_aws(sandbox, body, harness_fail)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "thrown" in result.stdout and "swallowed" not in result.stdout


def test_allow_fail_survives_stderr(sandbox):
    result = invoke_aws(sandbox, "$r = Invoke-Aws @('dynamodb','describe-table') -AllowFail\n"
                        "Write-Output \"result=[$r] code=$LASTEXITCODE\"\n",
                        {"fail": {"dynamodb describe-table": "ResourceNotFoundException"}})
    assert result.returncode == 0, result.stdout + result.stderr
    assert "result=[] code=254" in result.stdout


def test_stderr_is_not_part_of_the_value(sandbox):
    result = invoke_aws(sandbox, "Write-Output \"result=[$(Invoke-Aws @('sts','get-caller-identity'))]\"\n",
                        {"warn": ["sts get-caller-identity"]})
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"result=[{ACCOUNT}]" in result.stdout


@pytest.mark.parametrize("command,flag", [
    (["ssm", "put-parameter"], "--value"),
    (["cognito-idp", "admin-set-user-password"], "--password"),
])
def test_failure_message_hides_secrets(sandbox, command, flag):
    args = ",".join(f"'{a}'" for a in [*command, flag, "Test-Secret-Value-9!"])
    result = invoke_aws(sandbox, f"try {{ Invoke-Aws @({args}) }} catch {{ Write-Output \"$_\" }}\n",
                        {"fail": {" ".join(command): "Invalid parameter"}})
    output = result.stdout + result.stderr
    assert "Invalid parameter" in output, output
    assert flag in output
    assert "Test-Secret-Value-9!" not in output
