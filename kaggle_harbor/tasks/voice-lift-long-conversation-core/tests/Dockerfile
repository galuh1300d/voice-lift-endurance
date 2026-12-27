FROM python:3.12-slim

# Verifier image (separate from the agent sandbox). pytest and the CTRF report
# plugin are baked in, and the tests are copied in at build time, so test.sh
# needs no network at verification time.
WORKDIR /tests

COPY . /tests/

RUN python -m pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5 \
    && mkdir -p /app/out /logs/verifier
