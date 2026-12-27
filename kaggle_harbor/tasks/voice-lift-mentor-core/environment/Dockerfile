FROM python:3.12-slim

# Text-only task: the agent needs no packages, only the scenario and rubric.
WORKDIR /app

COPY data/ /app/data/
RUN mkdir -p /app/out
