# Worker image: one container = one persona. The base image already has Chromium and all system deps.
# The final stage is only COPY --link and settings, with no RUN and no WORKDIR, so BuildKit can push the
# image without unpacking the 3.8 GB base image (unpacking it filled the disk in AWS CloudShell).
# Needs BuildKit: docker buildx, or the default builder of Docker Desktop.

# The Python packages are installed in this stage. Same Python minor version as the base image (3.12),
# on an older glibc (bookworm) than the base's (noble), so every wheel pip picks here also loads there.
FROM python:3.12-slim-bookworm AS deps
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir --target /deps -r /tmp/requirements.txt

FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
COPY --link --from=deps /deps /app/deps
COPY --link ux_agent /app/ux_agent
COPY --link run.py /app/
ENV PYTHONPATH=/app/deps PYTHONUNBUFFERED=1 OUTPUT_DIR=/tmp/out LLM_PROVIDER=mock AWS_REGION=us-east-1
# JOB_ID, URL, GOAL, PERSONA, VIEWPORT, S3_BUCKET, JOBS_TABLE come from the ECS task override.
# The default LLM_PROVIDER=mock needs no key and gives simulated findings. For a real model the task
# definition sets LLM_PROVIDER (anthropic or gemini) and injects ANTHROPIC_API_KEY or GEMINI_API_KEY as a
# secret. Never bake a key into the image.
USER pwuser
CMD ["python", "/app/run.py"]
