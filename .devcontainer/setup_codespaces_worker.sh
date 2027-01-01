#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="/workspaces/BrainTumor-Segmentation-Final"
BACKEND="$ROOT/backend"
VENV="$BACKEND/.venv-worker"

echo "===== CODESPACES AI WORKER SETUP ====="

# Install Linux libraries required by OpenCV.
if ! ldconfig -p 2>/dev/null | grep -q 'libGL.so.1'; then
    echo "Installing OpenCV system libraries..."

    # A third-party Yarn repository may have a missing signing key.
    # Continue if Debian package indexes are still available.
    if ! sudo apt-get update; then
        echo "WARNING: Some package repositories failed to update."
        echo "Continuing with available Debian package indexes."
    fi

    sudo apt-get install -y libgl1 libglib2.0-0
else
    echo "OpenCV system libraries already available."
fi

cd "$BACKEND"

# Repair the Python interpreter symlink if the existing venv
# points to an old interpreter path after a Codespaces rebuild.
CURRENT_PYTHON="$(command -v python3.12 || true)"

if [[ -d "$VENV" && -L "$VENV/bin/python3.12" && -x "$CURRENT_PYTHON" ]]; then
    echo "Checking existing virtual environment interpreter..."
    ln -sfn "$CURRENT_PYTHON" "$VENV/bin/python3.12"
fi

# Create the environment only when it does not exist or is unusable.
if [[ ! -x "$VENV/bin/python" ]]; then
    echo "Creating AI worker virtual environment..."
    python3 -m venv "$VENV"
    "$VENV/bin/python" -m pip install --upgrade pip
    "$VENV/bin/python" -m pip install -r requirements-ai-worker.txt
else
    echo "Existing AI worker environment found."
    echo "Skipping dependency reinstall."
fi

echo "Checking installed package consistency..."
"$VENV/bin/python" -m pip check

echo "Checking OpenCV..."
"$VENV/bin/python" -c \
    "import cv2; print('OpenCV:', cv2.__version__)"

echo "Checking worker import..."
"$VENV/bin/python" -c \
    "from app.workers.inference_worker import run_worker; print('Worker import: OK')"

echo "Codespaces AI worker setup completed."
