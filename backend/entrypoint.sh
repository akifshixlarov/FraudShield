#!/bin/sh
set -e

echo "[FraudShield] Running Alembic database migrations..."
alembic upgrade head

echo "[FraudShield] Starting FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
