# /infra-backend
Cloud infra + API (Terraform/CDK, DynamoDB, S3, Cognito, API Gateway, Lambda, Step Functions, ECS Fargate, ECR). Owner: infra teammate.

Deploy and verify: see `INSTALL.md`. Tests (fake AWS, no credentials needed; needs PowerShell and Python):

    pip install -r infra-backend/tests/requirements.txt
    python -m pytest infra-backend/tests        # PS_EXE=powershell tests Windows PowerShell 5.1
