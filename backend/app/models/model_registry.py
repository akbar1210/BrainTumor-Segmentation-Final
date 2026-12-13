import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    model_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    model_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    model_format: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    model_path: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    input_width: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    input_height: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    input_channels: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    preprocessing_config: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    class_mapping: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    output_config: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
