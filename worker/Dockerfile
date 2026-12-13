# Week 3 draft. Base image already contains Chromium + all system deps.
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt || pip install --no-cache-dir --break-system-packages -r requirements.txt
COPY ux_agent ./ux_agent
COPY run.py .
ENV PYTHONUNBUFFERED=1 OUTPUT_DIR=/tmp/out LLM_PROVIDER=gemini AWS_REGION=us-east-1
# JOB_ID, URL, GOAL, PERSONA, VIEWPORT, S3_BUCKET, JOBS_TABLE come from the ECS task override;
# GEMINI_API_KEY from the task definition (never bake it into the image)
USER pwuser
CMD ["python", "run.py"]
