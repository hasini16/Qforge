#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-http://localhost:8000}"
USERS="${USERS:-50}"
SPAWN_RATE="${SPAWN_RATE:-10}"
DURATION="${DURATION:-60s}"

echo "Running QueueForge benchmark against ${HOST} (${USERS} users, ${DURATION})..."
locust -f benchmarks/locustfile.py \
  --headless \
  --host "${HOST}" \
  --users "${USERS}" \
  --spawn-rate "${SPAWN_RATE}" \
  --run-time "${DURATION}" \
  --csv benchmarks/results/run
