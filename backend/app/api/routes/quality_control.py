
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_current_user,
    require_roles,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.quality_control import (
    QualityReviewAction,
    QualityReviewDetail,
    QualityReviewQueueItem,
    QualityReviewSummary,
)
from app.services.quality_control_service import (
    get_review_detail,
    get_review_summary,
    list_review_queue,
    update_review_status,
)


router = APIRouter(
    prefix="/quality",
    tags=["Quality Control"],
)


@router.get(
    "/reviews",
    response_model=list[QualityReviewQueueItem],
)
def get_quality_review_queue(
    review_status: str | None = Query(
        default=None,
        pattern="^(pending|approved|rejected)$",
    ),
    search: str | None = Query(
        default=None,
        max_length=200,
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_review_queue(
        db=db,
        user=current_user,
        review_status=review_status,
        search=search,
    )


@router.get(
    "/reviews/summary",
    response_model=QualityReviewSummary,
)
def get_quality_review_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_review_summary(
        db=db,
        user=current_user,
    )


@router.get(
    "/reviews/{result_id}",
    response_model=QualityReviewDetail,
)
def get_quality_review(
    result_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_review_detail(
        db=db,
        user=current_user,
        result_id=result_id,
    )


@router.post(
    "/reviews/{result_id}/decision",
    response_model=QualityReviewDetail,
)
def submit_quality_review_decision(
    result_id: UUID,
    payload: QualityReviewAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles("admin", "researcher", "examiner"),
    ),
):
    return update_review_status(
        db=db,
        user=current_user,
        result_id=result_id,
        new_status=payload.status,
        notes=payload.notes,
    )
