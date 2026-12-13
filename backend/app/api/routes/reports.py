
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.evaluation_result import EvaluationResult
from app.models.user import User
from app.schemas.report import ReportExportResponse
from app.services.access_control import require_mri_access
from app.services.report_service import (
    build_csv_report,
    build_pdf_report,
    get_report_history,
    register_report_export,
)


router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)


def _get_accessible_evaluation(
    db: Session,
    user: User,
    evaluation_id: UUID,
) -> EvaluationResult:
    record = db.get(
        EvaluationResult,
        evaluation_id,
    )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riwayat evaluasi tidak ditemukan.",
        )

    require_mri_access(
        db=db,
        user=user,
        image_id=record.image_id,
        action="read",
    )

    return record


@router.get(
    "/evaluations/{evaluation_id}/pdf",
)
def export_evaluation_pdf(
    evaluation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    record = _get_accessible_evaluation(
        db,
        current_user,
        evaluation_id,
    )

    try:
        content = build_pdf_report(record)

        export_record = register_report_export(
            db=db,
            record=record,
            user=current_user,
            file_format="pdf",
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{export_record.file_name}"'
            ),
        },
    )


@router.get(
    "/evaluations/{evaluation_id}/csv",
)
def export_evaluation_csv(
    evaluation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    record = _get_accessible_evaluation(
        db,
        current_user,
        evaluation_id,
    )

    try:
        content = build_csv_report(record)

        export_record = register_report_export(
            db=db,
            record=record,
            user=current_user,
            file_format="csv",
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{export_record.file_name}"'
            ),
        },
    )


@router.get(
    "/history",
    response_model=list[ReportExportResponse],
)
def report_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_report_history(
        db=db,
        user=current_user,
    )
