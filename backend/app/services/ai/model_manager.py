from pathlib import Path
from threading import RLock

from app.services.ai.model_config import (
    AI_DEVICE,
    AI_MODEL_SOURCE,
    ATTENTION_UNET_FILENAME,
    ATTENTION_UNET_INPUT_SIZE,
    ATTENTION_UNET_PATH,
    ATTENTION_UNET_REPO_ID,
    HF_CACHE_DIR,
    HF_TOKEN,
    YOLO11_FILENAME,
    YOLO11_INPUT_SIZE,
    YOLO11_MODEL_PATH,
    YOLO11_REPO_ID,
)


class AIModelManager:
    """Loads each segmentation model once per process (API or worker)."""

    def __init__(self):
        self.attention_unet = None
        self.yolo11 = None
        self._lock = RLock()
        self.status = {
            "attention_unet": self._initial_status(
                ATTENTION_UNET_PATH,
                ATTENTION_UNET_REPO_ID,
                ATTENTION_UNET_FILENAME,
            ),
            "yolo11_seg": self._initial_status(
                YOLO11_MODEL_PATH,
                YOLO11_REPO_ID,
                YOLO11_FILENAME,
            ),
        }

    @staticmethod
    def _initial_status(
        local_path: Path, repo_id: str, filename: str
    ) -> dict:
        if AI_MODEL_SOURCE == "local":
            reference = str(local_path)
        elif AI_MODEL_SOURCE == "huggingface":
            reference = f"hf://{repo_id}/{filename}"
        elif local_path.is_file():
            reference = str(local_path)
        else:
            reference = f"hf://{repo_id}/{filename}"
        return {
            "loaded": False,
            "verified": False,
            "loading": False,
            "path": reference,
            "source": None,
            "error": None,
        }

    def _download_hf(self, repo_id: str, filename: str) -> Path:
        if not repo_id or not filename:
            raise RuntimeError(
                "Repository ID dan nama file Hugging Face wajib diisi."
            )
        try:
            from huggingface_hub import hf_hub_download
            kwargs = {
                "repo_id": repo_id,
                "filename": filename,
                "repo_type": "model",
                "cache_dir": HF_CACHE_DIR,
            }
            if HF_TOKEN:
                kwargs["token"] = HF_TOKEN
            path = Path(hf_hub_download(**kwargs))
        except Exception as error:
            raise RuntimeError(
                f"Unduhan Hugging Face gagal "
                f"({repo_id}/{filename}): {error}"
            ) from error
        if not path.is_file() or path.stat().st_size <= 0:
            raise RuntimeError(f"File Hugging Face tidak valid: {path}")
        return path

    def _model_candidates(
        self, local_path: Path, repo_id: str, filename: str
    ):
        """Yield (path, source); auto mode tries local first, then HF."""
        errors = []
        if AI_MODEL_SOURCE in {"local", "auto"}:
            if local_path.is_file() and local_path.stat().st_size > 0:
                yield local_path, "local"
            elif AI_MODEL_SOURCE == "local":
                raise FileNotFoundError(
                    f"File model lokal tidak ditemukan/kosong: {local_path}"
                )
            else:
                errors.append(
                    f"Model lokal tidak ditemukan: {local_path}"
                )
        if AI_MODEL_SOURCE in {"huggingface", "auto"}:
            try:
                yield self._download_hf(repo_id, filename), "huggingface"
            except Exception as error:
                errors.append(str(error))
        if errors:
            raise RuntimeError("; ".join(errors))

    def get_device(self) -> str:
        if AI_DEVICE != "auto":
            return AI_DEVICE
        try:
            import torch
            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def load_attention_unet(self) -> bool:
        with self._lock:
            if self.attention_unet is not None:
                return True
            state = self.status["attention_unet"]
            state.update(loading=True, error=None)
            errors = []
            try:
                import tensorflow as tf
                from app.services.ai.custom_layers import AttentionGate

                for model_path, source in self._model_candidates(
                    ATTENTION_UNET_PATH,
                    ATTENTION_UNET_REPO_ID,
                    ATTENTION_UNET_FILENAME,
                ):
                    try:
                        model = tf.keras.models.load_model(
                            str(model_path),
                            custom_objects={
                                "AttentionGate": AttentionGate
                            },
                            compile=False,
                            safe_mode=True,
                        )
                        expected = (
                            None,
                            ATTENTION_UNET_INPUT_SIZE,
                            ATTENTION_UNET_INPUT_SIZE,
                            3,
                        )
                        if tuple(model.input_shape) != expected:
                            raise ValueError(
                                f"Input model tidak sesuai: "
                                f"expected {expected}, "
                                f"got {model.input_shape}"
                            )
                        output_shape = model.output_shape
                        if (
                            isinstance(output_shape, list)
                            or output_shape[-1] != 4
                        ):
                            raise ValueError(
                                f"Output model harus 4 kelas, "
                                f"ditemukan {output_shape}"
                            )
                        self.attention_unet = model
                        state.update(
                            loaded=True,
                            verified=True,
                            loading=False,
                            path=str(model_path),
                            source=source,
                            error=None,
                        )
                        return True
                    except Exception as error:
                        errors.append(
                            f"{source} ({model_path}): {error}"
                        )
                        if AI_MODEL_SOURCE != "auto":
                            break
                raise RuntimeError(
                    " | ".join(errors)
                    or "Model Attention U-Net gagal dimuat."
                )
            except Exception as error:
                self.attention_unet = None
                state.update(
                    loaded=False,
                    verified=False,
                    loading=False,
                    error=str(error)
                )
                return False

    def load_yolo11(self) -> bool:
        with self._lock:
            if self.yolo11 is not None:
                return True
            state = self.status["yolo11_seg"]
            state.update(loading=True, error=None)
            errors = []
            try:
                from ultralytics import YOLO
                for model_path, source in self._model_candidates(
                    YOLO11_MODEL_PATH,
                    YOLO11_REPO_ID,
                    YOLO11_FILENAME,
                ):
                    try:
                        model = YOLO(str(model_path))
                        if model.task != "segment":
                            raise ValueError(
                                f"Task YOLO harus segment, "
                                f"ditemukan {model.task}."
                            )
                        expected = [
                            "Glioma",
                            "Meningioma",
                            "Pituitary",
                        ]
                        names = model.names
                        if isinstance(names, dict):
                            actual = [names[i] for i in sorted(names)]
                        else:
                            actual = list(names)
                        if actual != expected:
                            raise ValueError(
                                f"Nama class YOLO tidak sesuai. "
                                f"Expected {expected}, got {actual}"
                            )
                        model.to(self.get_device())
                        self.yolo11 = model
                        state.update(
                            loaded=True,
                            verified=True,
                            loading=False,
                            path=str(model_path),
                            source=source,
                            error=None,
                        )
                        return True
                    except Exception as error:
                        errors.append(
                            f"{source} ({model_path}): {error}"
                        )
                        if AI_MODEL_SOURCE != "auto":
                            break
                raise RuntimeError(
                    " | ".join(errors)
                    or "Model YOLO11-Seg gagal dimuat."
                )
            except Exception as error:
                self.yolo11 = None
                state.update(
                    loaded=False,
                    verified=False,
                    loading=False,
                    error=str(error)
                )
                return False

    def load_all(self) -> dict:
        attention_ok = self.load_attention_unet()
        yolo_ok = self.load_yolo11()
        return {"success": attention_ok and yolo_ok, **self.get_status()}

    def get_status(self) -> dict:
        return {
            "device": self.get_device(),
            "source": AI_MODEL_SOURCE,
            "ready": (
                self.attention_unet is not None
                and self.yolo11 is not None
            ),
            "models": {
                name: dict(value)
                for name, value in self.status.items()
            },
        }

    def get_attention_metadata(self) -> dict:
        if self.attention_unet is None:
            raise RuntimeError("Attention U-Net belum dimuat.")
        return {
            "model": "Attention U-Net",
            "input_size": ATTENTION_UNET_INPUT_SIZE,
            "input_shape": str(self.attention_unet.input_shape),
            "output_shape": str(self.attention_unet.output_shape),
            "num_classes": 4,
            "class_names": [
                "Background",
                "Glioma",
                "Meningioma",
                "Pituitary",
            ],
        }

    def get_yolo_metadata(self) -> dict:
        if self.yolo11 is None:
            raise RuntimeError("YOLO11-Seg belum dimuat.")
        return {
            "model": "YOLO11-Seg",
            "task": self.yolo11.task,
            "input_size": YOLO11_INPUT_SIZE,
            "num_classes": len(self.yolo11.names),
            "names": self.yolo11.names,
            "device": self.get_device(),
        }


ai_model_manager = AIModelManager()
