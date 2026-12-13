"""Administrative API for the configured AI model registry."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.db.session import get_db
from app.models.model_registry import ModelRegistry
from app.models.user import User
from app.api.routes.admin import record_audit_log

router = APIRouter(prefix="/models/registry", tags=["Model Registry"])


class ActiveUpdate(BaseModel):
    is_active: bool


class RegistryCreate(BaseModel):
    model_name: str = Field(min_length=2, max_length=150)
    model_type: str = Field(min_length=2, max_length=50)
    model_format: str = Field(min_length=2, max_length=20)
    model_path: str = Field(min_length=3, max_length=1000)
    input_width: int = Field(gt=0, le=8192)
    input_height: int = Field(gt=0, le=8192)
    input_channels: int = Field(default=3, gt=0, le=16)
    preprocessing_config: str | None = None
    class_mapping: str | None = None
    output_config: str | None = None
    is_active: bool = True


def _serialize(item: ModelRegistry) -> dict:
    return {
        "id": str(item.id),
        "model_name": item.model_name,
        "model_type": item.model_type,
        "model_format": item.model_format,
        "model_path": item.model_path,
        "input_width": item.input_width,
        "input_height": item.input_height,
        "input_channels": item.input_channels,
        "preprocessing_config": item.preprocessing_config,
        "class_mapping": item.class_mapping,
        "output_config": item.output_config,
        "is_active": item.is_active,
        "created_at": (
            item.created_at.isoformat() if item.created_at else None
        ),
    }


@router.get("")
def list_model_registry(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    items = db.scalars(
        select(ModelRegistry).order_by(ModelRegistry.created_at.desc())
    ).all()
    return [_serialize(item) for item in items]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_registry_entry(
    payload: RegistryCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    item = ModelRegistry(**payload.model_dump())
    db.add(item)
    db.flush()
    record_audit_log(
        db,
        actor_id=_admin.id,
        action="model_registry.created",
        entity_type="model_registry",
        entity_id=item.id,
        description=(
            f"Model registry entry created: {item.model_name}"
        ),
        details={
            "model_name": item.model_name,
            "model_path": item.model_path,
        },
    )
    db.commit()
    db.refresh(item)
    return _serialize(item)


@router.post("/register-defaults")
def register_default_models(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Idempotently register the two project models in the database."""
    defaults = [
        {
            "model_name": "Attention U-Net",
            "model_type": "TensorFlow / Keras",
            "model_format": "keras",
            "model_path": (
                "hf://Yohan1200/braintumor-attention-unet-model/"
                "model.keras"
            ),
            "input_width": 512,
            "input_height": 512,
            "input_channels": 3,
            "preprocessing_config": json.dumps(
                {
                    "color_mode": "RGB",
                    "normalization": "model_training_pipeline",
                }
            ),
            "class_mapping": json.dumps(
                {
                    "0": "Background",
                    "1": "Glioma",
                    "2": "Meningioma",
                    "3": "Pituitary",
                }
            ),
            "output_config": json.dumps(
                {"type": "semantic_segmentation", "classes": 4}
            ),
            "is_active": True,
        },
        {
            "model_name": "YOLO11-Seg",
            "model_type": "PyTorch / Ultralytics",
            "model_format": "pt",
            "model_path": (
                "hf://Yohan1200/braintumor-yolo11-model/best.pt"
            ),
            "input_width": 640,
            "input_height": 640,
            "input_channels": 3,
            "preprocessing_config": json.dumps(
                {"input_size": 640, "confidence_default": 0.25}
            ),
            "class_mapping": json.dumps(
                {
                    "0": "Glioma",
                    "1": "Meningioma",
                    "2": "Pituitary",
                }
            ),
            "output_config": json.dumps(
                {
                    "type": "instance_segmentation",
                    "application_class_ids": [1, 2, 3],
                }
            ),
            "is_active": True,
        },
    ]
    created = 0
    for values in defaults:
        existing = db.scalar(
            select(ModelRegistry).where(
                ModelRegistry.model_name == values["model_name"]
            )
        )
        if existing is None:
            db.add(ModelRegistry(**values))
            created += 1
        else:
            # Keep user-managed path/config; only ensure entry exists.
            continue
    if created:
        record_audit_log(
            db,
            actor_id=_admin.id,
            action="model_registry.defaults_registered",
            entity_type="model_registry",
            entity_id="default-models",
            description=(
                f"Registered {created} default model registry entries"
            ),
            details={
                "created_count": created,
                "models": [item["model_name"] for item in defaults],
            },
        )
    db.commit()
    items = db.scalars(
        select(ModelRegistry).order_by(ModelRegistry.created_at.desc())
    ).all()
    return {
        "created": created,
        "items": [_serialize(item) for item in items],
    }


@router.patch("/{registry_id}/active")
def set_registry_active(
    registry_id: UUID,
    payload: ActiveUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    item = db.get(ModelRegistry, registry_id)
    if item is None:
        raise HTTPException(
            status_code=404,
            detail="Model registry entry not found.",
        )
    previous_active = item.is_active
    item.is_active = payload.is_active
    record_audit_log(
        db,
        actor_id=_admin.id,
        action="model_registry.status_changed",
        entity_type="model_registry",
        entity_id=item.id,
        description=(
            f"Model registry status changed: {item.model_name}"
        ),
        details={
            "previous_is_active": previous_active,
            "is_active": item.is_active,
        },
    )
    db.commit()
    db.refresh(item)
    return _serialize(item)
