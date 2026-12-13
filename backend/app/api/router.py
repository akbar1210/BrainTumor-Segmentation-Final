
from fastapi import APIRouter

from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.mri import router as mri_router
from app.api.routes.patients import router as patients_router
from app.api.routes.ai_models import router as ai_models_router
from app.api.routes.ai_inference import router as ai_inference_router
from app.api.routes.segmentation import router as segmentation_router
from app.api.routes.evaluation import router as evaluation_router
from app.api.routes.admin import router as admin_router
from app.api.routes.health import router as health_router
from app.api.routes.quality_control import router as quality_control_router
from app.api.routes.reports import router as reports_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.monitoring import router as monitoring_router
from app.api.routes.datasets import router as datasets_router
from app.api.routes.ai_preprocessing import (
    router as ai_preprocessing_router,
)
from app.api.routes.experiments import router as experiments_router
from app.api.routes.profile import router as profile_router
from app.api.routes.model_registry import router as model_registry_router


api_router = APIRouter(
    prefix="/api",
)


# ============================================================
# AUTHENTICATION
# ============================================================

api_router.include_router(
    auth_router,
    prefix="/auth",
    tags=["Authentication"],
)


# ============================================================
# DASHBOARD
# ============================================================

api_router.include_router(
    dashboard_router,
    prefix="/dashboard",
    tags=["Dashboard"],
)


# ============================================================
# PATIENTS & MRI
# ============================================================

api_router.include_router(
    patients_router,
    prefix="/patients",
    tags=["Patients"],
)

api_router.include_router(mri_router)


# ============================================================
# AI MODEL & SEGMENTATION
# ============================================================

api_router.include_router(ai_models_router)
api_router.include_router(model_registry_router)
api_router.include_router(ai_inference_router)
api_router.include_router(segmentation_router)


# ============================================================
# EVALUATION & QUALITY CONTROL
# ============================================================

api_router.include_router(evaluation_router)
api_router.include_router(quality_control_router)


# ============================================================
# ADMINISTRATION & AUDIT TRAIL
# Audit Trail endpoint is implemented in admin.py
# ============================================================

api_router.include_router(admin_router)


# ============================================================
# REPORTS & ANALYTICS
# ============================================================

api_router.include_router(reports_router)
api_router.include_router(analytics_router)


# ============================================================
# HEALTH
# ============================================================

api_router.include_router(
    health_router,
    prefix="/health",
    tags=["Health"],
)


# ============================================================
# STAGE 22: SYSTEM MONITORING
# ============================================================

api_router.include_router(monitoring_router)


# ============================================================
# STAGE 23: DATASET MANAGEMENT & VERSIONING
# ============================================================

api_router.include_router(datasets_router)

# ============================================================
# STAGE 24: MRI 2D PREPROCESSING
# ============================================================

api_router.include_router(ai_preprocessing_router)

# STAGE 26: EXPERIMENT TRACKING
api_router.include_router(experiments_router)

# ============================================================
# USER PROFILE
# ============================================================

api_router.include_router(
    profile_router,
    prefix="/profile",
    tags=["Profile"],
)
