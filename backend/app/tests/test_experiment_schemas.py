
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.schemas.experiment import (
    ExperimentCreate,
    ExperimentRunCreate,
)


def test_experiment_create_defaults_and_alias():
    payload = ExperimentCreate(
        name="Baseline experiment",
        model_name="attention_unet",
    )

    dumped = payload.model_dump(
        by_alias=False,
    )

    assert dumped["model_parameters"] == {}
    assert dumped["random_seed"] is None


def test_experiment_create_rejects_unknown_model():
    with pytest.raises(ValidationError):
        ExperimentCreate(
            name="Invalid model",
            model_name="unknown",
        )


def test_run_requires_segmentation_result():
    with pytest.raises(ValidationError):
        ExperimentRunCreate()


def test_run_accepts_segmentation_result():
    result_id = uuid4()

    payload = ExperimentRunCreate(
        segmentation_result_id=result_id,
    )

    assert payload.segmentation_result_id == result_id
