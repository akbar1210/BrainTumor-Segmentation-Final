#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="/workspaces/BrainTumor-Segmentation-Final"
RUNTIME="$ROOT/backend/.worker-runtime"
LOG_DIR="$ROOT/backend/.worker-logs"

PID_FILE="$RUNTIME/codespaces-worker.pid"
LOCK_FILE="$RUNTIME/watchdog.lock"
START_SCRIPT="$ROOT/.devcontainer/start_codespaces_worker.sh"

mkdir -p "$RUNTIME" "$LOG_DIR"

# Ensure only one watchdog instance runs.
exec 8>"$LOCK_FILE"

if ! flock -n 8; then
    echo "$(date -Is) Watchdog already running."
    exit 0
fi

echo "$(date -Is) Codespaces worker watchdog started."

while true; do
    WORKER_ALIVE=false

    if [[ -f "$PID_FILE" ]]; then
        WORKER_PID="$(cat "$PID_FILE" 2>/dev/null || true)"

        if [[ "$WORKER_PID" =~ ^[0-9]+$ ]] \
            && kill -0 "$WORKER_PID" 2>/dev/null; then

            WORKER_STATE="$(ps -p "$WORKER_PID" -o stat= 2>/dev/null || true)"
            WORKER_CMD="$(ps -p "$WORKER_PID" -o args= 2>/dev/null || true)"

            if [[ "$WORKER_STATE" != Z* ]] \
                && [[ "$WORKER_CMD" == *"app.workers.inference_worker"* ]]; then
                WORKER_ALIVE=true
            fi
        fi
    fi

    if [[ "$WORKER_ALIVE" == false ]]; then
        echo "$(date -Is) Worker process missing. Attempting restart."

        if bash "$START_SCRIPT"; then
            echo "$(date -Is) Worker startup command completed."
        else
            echo "$(date -Is) ERROR: Worker restart failed."
        fi
    fi

    sleep 10
done
