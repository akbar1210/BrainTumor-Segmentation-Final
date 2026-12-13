"""Stable application-service facade for synchronous AI inference.

The API layer imports this module rather than depending directly on the
lower-level model execution engine. Model loading, preprocessing, and mask
generation remain implemented in ``app.services.ai``.
"""

from pathlib import Path
from typing import Any

from app.services.ai.inference_engine import (
    run_compare as _run_compare,
    run_inference as _run_inference,
)


def run_inference(
    file_path: str | Path,
    model_name: str,
    confidence: float = 0.25,
) -> dict[str, Any]:
    """Run one configured segmentation model against an MRI image."""
    return _run_inference(
        file_path=file_path,
        model_name=model_name,
        confidence=confidence,
    )


def run_compare(
    file_path: str | Path,
    confidence: float = 0.25,
) -> dict[str, Any]:
    """Run Attention U-Net and YOLO11-Seg against the same MRI image."""
    return _run_compare(
        file_path=file_path,
        confidence=confidence,
    )
