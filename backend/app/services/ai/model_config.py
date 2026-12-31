import os
from pathlib import Path

from dotenv import load_dotenv


# model_config.py -> ai -> services -> app -> backend -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[4]
BACKEND_ROOT = PROJECT_ROOT / "backend"

# Backend settings take precedence; root .env is a convenient alternative.
load_dotenv(BACKEND_ROOT / ".env")
load_dotenv(PROJECT_ROOT / ".env", override=False)


def resolve_path(raw_value: str, *, base: Path = PROJECT_ROOT) -> Path:
    path = Path(raw_value).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve()


def _required_env(name: str, default: str) -> str:
    value = os.getenv(name, default).strip()
    if not value:
        raise ValueError(f"{name} tidak boleh kosong.")
    return value


ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
AI_MODEL_SOURCE = os.getenv("AI_MODEL_SOURCE", "local").strip().lower()
if AI_MODEL_SOURCE not in {"auto", "local", "huggingface"}:
    raise ValueError("AI_MODEL_SOURCE harus auto, local, atau huggingface.")

HF_TOKEN = os.getenv("HF_TOKEN", "").strip()
MODEL_DIR = resolve_path(
    os.getenv("MODEL_DIR", str(PROJECT_ROOT / "model-files"))
)
HF_CACHE_DIR = str(
    resolve_path(
        os.getenv("HF_HOME", str(MODEL_DIR / ".hf-cache"))
    )
)

ATTENTION_UNET_REPO_ID = _required_env(
    "ATTENTION_UNET_REPO_ID",
    "Yohan1200/braintumor-attention-unet-model",
)
ATTENTION_UNET_FILENAME = _required_env(
    "ATTENTION_UNET_FILENAME", "model.keras"
)
YOLO11_REPO_ID = _required_env(
    "YOLO11_REPO_ID",
    "Yohan1200/braintumor-yolo11-model",
)
YOLO11_FILENAME = _required_env("YOLO11_FILENAME", "best.pt")

# Filenames are deliberately restricted to a single path component. This
# prevents an environment value from escaping the persistent model directory.
for _name, _filename in (
    ("ATTENTION_UNET_FILENAME", ATTENTION_UNET_FILENAME),
    ("YOLO11_FILENAME", YOLO11_FILENAME),
):
    if Path(_filename).name != _filename or _filename in {".", ".."}:
        raise ValueError(f"{_name} harus berupa nama file, tanpa direktori.")

ATTENTION_UNET_PATH = resolve_path(
    os.getenv(
        "ATTENTION_UNET_PATH",
        str(MODEL_DIR / "attention_unet" / ATTENTION_UNET_FILENAME),
    )
)
YOLO11_MODEL_PATH = resolve_path(
    os.getenv(
        "YOLO11_MODEL_PATH",
        str(MODEL_DIR / "yolo11_seg" / YOLO11_FILENAME),
    )
)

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
