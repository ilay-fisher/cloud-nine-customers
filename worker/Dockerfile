# Worker image: one container = one persona. The base image already has Chromium and all system deps.
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt || pip install --no-cache-dir --break-system-packages -r requirements.txt
COPY ux_agent ./ux_agent
COPY run.py .
ENV PYTHONUNBUFFERED=1 OUTPUT_DIR=/tmp/out LLM_PROVIDER=mock AWS_REGION=us-east-1
# JOB_ID, URL, GOAL, PERSONA, VIEWPORT, S3_BUCKET, JOBS_TABLE come from the ECS task override.
# The default LLM_PROVIDER=mock needs no key and gives simulated findings. For a real model the task
# definition sets LLM_PROVIDER (anthropic or gemini) and injects ANTHROPIC_API_KEY or GEMINI_API_KEY as a
# secret. Never bake a key into the image.
USER pwuser
CMD ["python", "run.py"]
