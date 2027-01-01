#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="/workspaces/BrainTumor-Segmentation-Final"
BACKEND="$ROOT/backend"
PYTHON="$BACKEND/.venv-worker/bin/python"

RUNTIME="$BACKEND/.worker-runtime"
LOG_DIR="$BACKEND/.worker-logs"
PID_FILE="$RUNTIME/codespaces-worker.pid"
LOCK_FILE="$RUNTIME/start.lock"
LOG_FILE="$LOG_DIR/codespaces-worker.log"

mkdir -p "$RUNTIME" "$LOG_DIR"
cd "$BACKEND"

if [[ ! -x "$PYTHON" ]]; then
    echo "ERROR: Worker Python environment is missing."
    exit 1
fi

required_vars=(
    DATABASE_URL
    JWT_SECRET_KEY
    BLOMP_BUCKET
    BLOMP_ENDPOINT_URL
    BLOMP_REGION
    BLOMP_S3_ACCESS_KEY_ID
    BLOMP_S3_SECRET_ACCESS_KEY
)

for key in "${required_vars[@]}"; do
    if [[ -z "${!key:-}" ]]; then
        echo "ERROR: Missing environment variable: $key"
        exit 1
    fi
done

export INFERENCE_WORKER_PROVIDER=codespaces
export MRI_STORAGE_BACKEND=blomp

exec 9>"$LOCK_FILE"
flock -n 9 || exit 0

if [[ -f "$PID_FILE" ]]; then
    OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"

    if [[ "$OLD_PID" =~ ^[0-9]+$ ]] && kill -0 "$OLD_PID" 2>/dev/null; then
        CMDLINE="$(ps -p "$OLD_PID" -o args= 2>/dev/null || true)"

        if [[ "$CMDLINE" == *"app.workers.inference_worker"* ]]; then
            echo "Worker already running: PID $OLD_PID"
            exit 0
        fi
    fi

    rm -f "$PID_FILE"
fi

echo "Starting Codespaces AI worker..."

nohup "$PYTHON" -m app.workers.inference_worker \
    >> "$LOG_FILE" 2>&1 &

WORKER_PID=$!
echo "$WORKER_PID" > "$PID_FILE"

sleep 3

if kill -0 "$WORKER_PID" 2>/dev/null; then
    echo "Worker started. PID: $WORKER_PID"
    echo "Log: $LOG_FILE"
else
    rm -f "$PID_FILE"
    echo "ERROR: Worker failed to start. Inspect log."
    exit 1
fi
