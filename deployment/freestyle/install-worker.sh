#!/usr/bin/env bash
set -euo pipefail

APP_ROOT="/opt/brain-tumor-worker"
REPO_ROOT="$APP_ROOT/repo"
BACKEND_ROOT="$REPO_ROOT/backend"
VENV="$APP_ROOT/.venv"
SERVICE_SOURCE="$REPO_ROOT/deployment/freestyle/brain-tumor-worker.service"
ENV_EXAMPLE="$REPO_ROOT/deployment/freestyle/worker.env.example"
ENV_FILE="$APP_ROOT/worker.env"

if [[ "$(id -un)" != "ubuntu" ]]; then
  echo "Run this script as user ubuntu (not root)." >&2
  exit 1
fi
if [[ ! -d "$BACKEND_ROOT/app" ]]; then
  echo "Backend source not found: $BACKEND_ROOT" >&2
  exit 1
fi
if [[ ! -f "$SERVICE_SOURCE" || ! -f "$ENV_EXAMPLE" ]]; then
  echo "Freestyle deployment files are missing from the repository." >&2
  exit 1
fi

if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi

if [[ ! -f "$ENV_FILE" ]]; then
  install -m 600 "$ENV_EXAMPLE" "$ENV_FILE"
  echo "Created $ENV_FILE. Edit it and replace every REPLACE_* value." >&2
  echo "Then run this script again." >&2
  exit 2
fi

if grep -q 'REPLACE_WITH_' "$ENV_FILE"; then
  echo "worker.env still contains REPLACE_WITH_ placeholders." >&2
  exit 3
fi

"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -r "$BACKEND_ROOT/requirements-ai-worker.txt"

sudo install -m 644 "$SERVICE_SOURCE" /etc/systemd/system/brain-tumor-worker.service
sudo systemctl daemon-reload
sudo systemctl enable brain-tumor-worker.service
sudo systemctl restart brain-tumor-worker.service
sudo systemctl --no-pager --full status brain-tumor-worker.service
