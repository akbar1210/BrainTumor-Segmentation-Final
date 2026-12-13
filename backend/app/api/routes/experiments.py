
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User

from app.schemas.experiment import (
    ExperimentCreate,
    ExperimentUpdate,
    ExperimentResponse,
    ExperimentRunCreate,
    ExperimentRunResponse,
)

from app.services.experiment_service import (
    add_experiment_run,
    compare_experiments,
    create_experiment,
    get_experiment,
    list_experiments,
    update_experiment,
)


router = APIRouter(
    prefix="/experiments",
    tags=["Experiment Tracking"],
)


@router.get(
    "",
    response_model=list[ExperimentResponse],
)
def get_experiments(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return list_experiments(db, user)


@router.post(
    "",
    response_model=ExperimentResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_experiment(
    payload: ExperimentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return create_experiment(
        db,
        payload.model_dump(by_alias=False),
        user,
    )


@router.get("/compare")
def compare(
    ids: list[UUID] = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return compare_experiments(
        db,
        ids,
        user,
    )


@router.get(
    "/{experiment_id}",
    response_model=ExperimentResponse,
)
def get_experiment_detail(
    experiment_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return get_experiment(
        db,
        experiment_id,
        user,
    )


@router.patch(
    "/{experiment_id}",
    response_model=ExperimentResponse,
)
def patch_experiment(
    experiment_id: UUID,
    payload: ExperimentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = get_experiment(
        db,
        experiment_id,
        user,
    )

    return update_experiment(
        db,
        item,
        payload.model_dump(
            exclude_unset=True,
            by_alias=False,
        ),
        user,
    )


@router.post(
    "/{experiment_id}/runs",
    response_model=ExperimentRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_run(
    experiment_id: UUID,
    payload: ExperimentRunCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = get_experiment(
        db,
        experiment_id,
        user,
    )

    return add_experiment_run(
        db,
        item,
        payload.segmentation_result_id,
        payload.evaluation_result_id,
        payload.notes,
        user,
    )
