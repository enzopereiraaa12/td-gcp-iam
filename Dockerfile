FROM python:3.12-slim
RUN pip install --upgrade pip
RUN pip install --no-cache-dir google-cloud-storage
