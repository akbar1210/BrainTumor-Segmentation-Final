import os
from pathlib import Path

from dotenv import load_dotenv


# model_config.py -> ai -> services -> app -> backend -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[4]
BACKEND_ROOT = PROJECT_ROOT / "backend"

# Backend settings take precedence; root .env is a convenient alternative.
load_dotenv(BACKEND_ROOT / ".env")
load_dotenv(PROJECT_ROOT / ".env", override=False)


def resolve_model_path(env_name: str, default: str) -> Path:
    raw_path = os.getenv(env_name, default).strip()
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()

# auto = prefer a valid local artifact, otherwise download from Hugging Face.
# Explicit local / huggingface modes remain available for deterministic
# deploys.
AI_MODEL_SOURCE = os.getenv("AI_MODEL_SOURCE", "auto").strip().lower()
if AI_MODEL_SOURCE not in {"auto", "local", "huggingface"}:
    raise ValueError("AI_MODEL_SOURCE harus auto, local, atau huggingface.")

HF_TOKEN = os.getenv("HF_TOKEN", "").strip()
_raw_hf_cache = os.getenv("HF_HOME", "").strip()
if _raw_hf_cache:
    _hf_cache_path = Path(_raw_hf_cache).expanduser()
    if not _hf_cache_path.is_absolute():
        _hf_cache_path = PROJECT_ROOT / _hf_cache_path
    HF_CACHE_DIR = str(_hf_cache_path.resolve())
else:
    HF_CACHE_DIR = None

ATTENTION_UNET_REPO_ID = os.getenv(
    "ATTENTION_UNET_REPO_ID",
    "Yohan1200/braintumor-attention-unet-model",
).strip()
ATTENTION_UNET_FILENAME = os.getenv(
    "ATTENTION_UNET_FILENAME", "model.keras"
).strip()
YOLO11_REPO_ID = os.getenv(
    "YOLO11_REPO_ID",
    "Yohan1200/braintumor-yolo11-model",
).strip()
YOLO11_FILENAME = os.getenv("YOLO11_FILENAME", "best.pt").strip()

# Checkpoint locations are intentionally fixed inside this project.
# Environment variables cannot redirect model loading to Kaggle/HF/other paths.
ATTENTION_UNET_PATH = (
    PROJECT_ROOT / "model-files" / "attention_unet" / "model.keras"
).resolve()
YOLO11_MODEL_PATH = (
    PROJECT_ROOT / "model-files" / "yolo11_seg" / "best.pt"
).resolve()

ATTENTION_UNET_INPUT_SIZE = int(
    os.getenv("ATTENTION_UNET_INPUT_SIZE", "512")
)
YOLO11_INPUT_SIZE = int(os.getenv("YOLO11_INPUT_SIZE", "640"))
if ATTENTION_UNET_INPUT_SIZE != 512:
    raise ValueError(
        "Model Attention U-Net saat ini dikonfigurasi untuk 512x512."
    )
if YOLO11_INPUT_SIZE != 640:
    raise ValueError(
        "Model YOLO11-Seg saat ini dikonfigurasi untuk 640x640."
    )

AI_DEVICE = os.getenv("AI_DEVICE", "auto").strip().lower()
if AI_DEVICE not in {"auto", "cpu", "cuda"}:
    raise ValueError("AI_DEVICE harus auto, cpu, atau cuda.")
