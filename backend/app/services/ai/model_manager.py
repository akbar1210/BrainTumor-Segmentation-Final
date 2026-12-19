from pathlib import Path
from threading import RLock

from app.services.ai.model_config import (
    AI_DEVICE,
    ATTENTION_UNET_FILENAME,
    ATTENTION_UNET_INPUT_SIZE,
    ATTENTION_UNET_PATH,
    ATTENTION_UNET_REPO_ID,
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
        # Project policy: checkpoints must always come from model-files/.
        # Keep legacy env variables readable, but never resolve/download
        # HF artifacts.
        reference = str(local_path)
        return {
            "loaded": False,
            "verified": False,
            "loading": False,
            "path": reference,
            "source": None,
            "error": None,
        }

    def _model_candidates(
        self, local_path: Path, repo_id: str, filename: str
    ):
        """Yield only the checkpoint stored inside this project."""
        if not local_path.is_file() or local_path.stat().st_size <= 0:
            raise FileNotFoundError(
                f"Checkpoint proyek tidak ditemukan atau kosong: "
                f"{local_path}. Model tidak akan diunduh atau diganti "
                "dari sumber eksternal."
            )
        yield local_path, "project:model-files"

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
                        is_valid_output = (
                            not isinstance(output_shape, list)
                            and len(output_shape) == 4
                            and output_shape[-1] == 4
                        )
                        if not is_valid_output:
                            raise ValueError(
                                "Output model harus "
                                "(batch, height, width, 4), "
                                f"ditemukan {output_shape}"
                            )
                        # Validate checkpoint architecture metadata:
                        # 4-channel softmax.
                        final_activation = getattr(
                            model.layers[-1], "activation", None
                        )
                        activation_name = getattr(
                            final_activation, "__name__", ""
                        )
                        if activation_name != "softmax":
                            raise ValueError(
                                "Output checkpoint Attention U-Net bukan "
                                "softmax 4-channel; interpretasi "
                                "1-P(background) tidak aman."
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
                    error=str(error),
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
                    error=str(error),
                )
                return False

    def load_all(self) -> dict:
        attention_ok = self.load_attention_unet()
        yolo_ok = self.load_yolo11()
        return {
            "success": attention_ok and yolo_ok,
            **self.get_status(),
        }

    def get_status(self) -> dict:
        return {
            "device": self.get_device(),
            "source": "project:model-files",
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
