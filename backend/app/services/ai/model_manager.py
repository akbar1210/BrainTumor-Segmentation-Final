import gc
import shutil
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
        return {
            "loaded": False,
            "verified": False,
            "loading": False,
            "path": str(local_path),
            "source": None,
            "error": None,
        }

    def _model_candidates(
        self, local_path: Path, repo_id: str, filename: str
    ):
        """Resolve a local checkpoint or download it from Hugging Face.

        AI_MODEL_SOURCE=local: local file is mandatory.
        AI_MODEL_SOURCE=huggingface: always resolve from the configured
        HF repo.
        AI_MODEL_SOURCE=auto: use a non-empty local file first,
        otherwise HF.

        Downloaded artifacts are copied into MODEL_DIR so the worker can
        reuse them after process restarts without downloading once per
        inference job.
        """
        local_valid = (
            local_path.is_file()
            and local_path.stat().st_size > 0
        )
        if AI_MODEL_SOURCE in {"local", "auto"} and local_valid:
            yield local_path, "local:model-dir"
            if AI_MODEL_SOURCE == "local":
                return

        if AI_MODEL_SOURCE == "local":
            raise FileNotFoundError(
                "Checkpoint lokal tidak ditemukan atau kosong: "
                f"{local_path}"
            )

        try:
            from huggingface_hub import hf_hub_download
        except ImportError as error:
            raise RuntimeError(
                "huggingface-hub belum terpasang pada AI worker."
            ) from error

        local_path.parent.mkdir(parents=True, exist_ok=True)
        downloaded_path = Path(
            hf_hub_download(
                repo_id=repo_id,
                filename=filename,
                token=HF_TOKEN or None,
                cache_dir=HF_CACHE_DIR,
            )
        )
        if (
            not downloaded_path.is_file()
            or downloaded_path.stat().st_size <= 0
        ):
            raise RuntimeError(
                "Hugging Face mengembalikan checkpoint kosong: "
                f"{repo_id}/{filename}"
            )
        if downloaded_path.resolve() != local_path.resolve():
            shutil.copy2(downloaded_path, local_path)
        if (
            not local_path.is_file()
            or local_path.stat().st_size <= 0
        ):
            raise RuntimeError(
                "Checkpoint gagal disimpan ke direktori persisten: "
                f"{local_path}"
            )
        yield local_path, f"huggingface:{repo_id}/{filename}"

    def prepare_checkpoints(self) -> dict:
        """Download/resolve both checkpoints without importing runtimes."""
        prepared = {}
        for key, path, repo_id, filename in (
            (
                "attention_unet",
                ATTENTION_UNET_PATH,
                ATTENTION_UNET_REPO_ID,
                ATTENTION_UNET_FILENAME,
            ),
            (
                "yolo11_seg",
                YOLO11_MODEL_PATH,
                YOLO11_REPO_ID,
                YOLO11_FILENAME,
            ),
        ):
            try:
                final_path, source = next(
                    self._model_candidates(path, repo_id, filename)
                )
            except StopIteration as error:
                raise RuntimeError(
                    f"Checkpoint {key} tidak berhasil disiapkan."
                ) from error
            prepared[key] = {
                "path": str(final_path),
                "source": source,
                "size_bytes": final_path.stat().st_size,
            }
        return prepared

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
                                "Output checkpoint Attention U-Net "
                                "bukan softmax 4-channel; interpretasi "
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
                        continue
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
                            actual = [
                                names[i] for i in sorted(names)
                            ]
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
                        continue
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

    def unload_all(self) -> dict:
        """Release both model objects and reclaim process memory."""

        with self._lock:
            attention_was_loaded = self.attention_unet is not None
            yolo_was_loaded = self.yolo11 is not None

            self.attention_unet = None
            self.yolo11 = None

            if attention_was_loaded:
                try:
                    import tensorflow as tf
                    tf.keras.backend.clear_session()
                except Exception:
                    pass

            if yolo_was_loaded:
                try:
                    import torch
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                except Exception:
                    pass

            gc.collect()

            for state in self.status.values():
                state.update(
                    loaded=False,
                    verified=False,
                    loading=False,
                    error=None,
                )

            return {
                "success": True,
                **self.get_status(),
            }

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
