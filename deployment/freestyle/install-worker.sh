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

if [[ ! -f "$BACKEND_ROOT/requirements-ai-worker.txt" ]]; then
  echo "Missing worker requirements: $BACKEND_ROOT/requirements-ai-worker.txt" >&2
  exit 1
fi

if [[ ! -f "$BACKEND_ROOT/app/scripts/download_ai_models.py" ]]; then
  echo "Missing model preparation script: $BACKEND_ROOT/app/scripts/download_ai_models.py" >&2
  exit 1
fi

python3 - <<'PYTHON_CHECK'
import sys
if sys.version_info < (3, 11):
    raise SystemExit(
        "Freestyle worker requires Python 3.11 or newer "
        "for the pinned PyTorch 2.15.0 wheel."
    )
print("Python:", sys.version.split()[0])
PYTHON_CHECK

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


# Install the complete worker stack first.
"$VENV/bin/python" -m pip install \
  -r "$BACKEND_ROOT/requirements-ai-worker.txt"

# Reinstall the exact CPU-only PyTorch wheels last.
# --no-deps preserves the dependencies installed above.
"$VENV/bin/python" -m pip install \
  --force-reinstall \
  --no-deps \
  torch==2.15.0 \
  torchvision==0.29.2 \
  --index-url https://download.pytorch.org/whl/cpu

# Validate versions and ensure the installed build is CPU-only.
"$VENV/bin/python" - <<'PY'
import torch
import torchvision

torch_version = torch.__version__.split("+", 1)[0]
torchvision_version = torchvision.__version__.split("+", 1)[0]

print("torch:", torch.__version__)
print("torchvision:", torchvision.__version__)
print("CUDA build:", torch.version.cuda)
print("CUDA available:", torch.cuda.is_available())

if torch_version != "2.15.0":
    raise SystemExit(f"Expected torch 2.15.0, found {torch.__version__}")

if torchvision_version != "0.29.2":
    raise SystemExit(
        f"Expected torchvision 0.29.2, found {torchvision.__version__}"
    )

if torch.version.cuda is not None:
    raise SystemExit(
        f"Expected CPU-only PyTorch, but CUDA build detected: {torch.version.cuda}"
    )

if torch.cuda.is_available():
    raise SystemExit("Expected CPU-only PyTorch, but CUDA is available.")

print("PyTorch CPU validation: PASSED")
PY

# Validate installed Python package dependencies.
"$VENV/bin/python" -m pip check

sudo install -m 644 "$SERVICE_SOURCE" /etc/systemd/system/brain-tumor-worker.service
sudo systemctl daemon-reload
sudo systemctl enable brain-tumor-worker.service
sudo systemctl restart brain-tumor-worker.service
sudo systemctl --no-pager --full status brain-tumor-worker.service
