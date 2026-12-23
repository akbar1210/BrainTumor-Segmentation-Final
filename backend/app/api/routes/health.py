from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db


router = APIRouter()


@router.get("/health", tags=["Health"])
def health_check(
    db: Session = Depends(get_db),
):
    """
    Check API and database availability using a lightweight read-only query.
    """
    database_status = "healthy"

    try:
        db.execute(text("SELECT 1"))
    except Exception:
        database_status = "unavailable"

    api_status = "healthy" if database_status == "healthy" else "degraded"

    return {
        "status": api_status,
        "message": (
            "BrainTumor Segmentation API and database are healthy."
            if database_status == "healthy"
            else "API is running, but database connectivity is unavailable."
        ),
        "database": database_status,
    }
