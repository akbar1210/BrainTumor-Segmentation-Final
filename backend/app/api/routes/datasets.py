
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db

from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.dataset_version_image import DatasetVersionImage
from app.models.user import User

from app.schemas.dataset import (
    DatasetCreate,
    DatasetImageResponse,
    DatasetIntegrityResponse,
    DatasetListItem,
    DatasetProvenanceOption,
    DatasetResponse,
    DatasetVersionCreate,
    DatasetVersionResponse,
)

from app.services.access_control import (
    require_mri_access,
)

from app.services.dataset_service import (
    DatasetServiceError,
    create_dataset,
    create_dataset_version,
    verify_dataset_version,
)


router = APIRouter(
    prefix="/datasets",
    tags=["Datasets"],
)


def ensure_dataset_manager(user: User) -> None:
    if user.role not in {"admin", "researcher", "examiner"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Hanya admin, researcher, dan examiner yang dapat "
                "mengelola dataset."
            ),
        )


def ensure_dataset_owner(
    dataset: Dataset,
    user: User,
) -> None:
    if user.role == "admin":
        return

    if dataset.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Anda tidak memiliki akses pengelolaan dataset ini."
            ),
        )


def ensure_image_read_access(
    db: Session,
    user: User,
    image_id: UUID,
) -> None:
    require_mri_access(
        db=db,
        user=user,
        image_id=image_id,
        action="read",
    )


def get_dataset_or_404(
    db: Session,
    dataset_id: UUID,
) -> Dataset:
    dataset = db.scalar(
        select(Dataset).where(
            Dataset.id == dataset_id
        )
    )

    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset tidak ditemukan.",
        )

    return dataset


def get_version_or_404(
    db: Session,
    dataset_id: UUID,
    version_id: UUID,
) -> DatasetVersion:
    version = db.scalar(
        select(DatasetVersion).where(
            DatasetVersion.id == version_id,
            DatasetVersion.dataset_id == dataset_id,
        )
    )

    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Versi dataset tidak ditemukan.",
        )

    return version


def get_version_images(
    db: Session,
    version_id: UUID,
) -> list[DatasetVersionImage]:
    return list(
        db.scalars(
            select(DatasetVersionImage)
            .where(
                DatasetVersionImage.dataset_version_id
                == version_id
            )
            .order_by(
                DatasetVersionImage.position.asc()
            )
        ).all()
    )


def get_accessible_version_images(
    db: Session,
    user: User,
    version_id: UUID,
) -> list[DatasetVersionImage]:
    items = get_version_images(
        db,
        version_id,
    )

    if user.role == "admin":
        return items

    accessible = []

    for item in items:
        try:
            ensure_image_read_access(
                db,
                user,
                item.image_id,
            )
            accessible.append(item)

        except HTTPException:
            continue

    return accessible


# ============================================================
# DATASET PROVENANCE OPTIONS
# ============================================================

@router.get(
    "/image/{image_id}/provenance-options",
    response_model=list[DatasetProvenanceOption],
)
def get_image_provenance_options(
    image_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Mengambil semua snapshot dataset yang memuat MRI terpilih.

    Admin dapat melihat seluruh snapshot.
    Researcher hanya melihat dataset miliknya.
    Annotator/viewer dibatasi oleh akses baca MRI.
    """

    ensure_image_read_access(
        db,
        current_user,
        image_id,
    )

    statement = (
        select(
            DatasetVersionImage,
            DatasetVersion,
            Dataset,
        )
        .join(
            DatasetVersion,
            DatasetVersion.id
            == DatasetVersionImage.dataset_version_id,
        )
        .join(
            Dataset,
            Dataset.id == DatasetVersion.dataset_id,
        )
        .where(
            DatasetVersionImage.image_id == image_id
        )
        .order_by(
            DatasetVersion.created_at.desc(),
            Dataset.name.asc(),
        )
    )

    if current_user.role in {"researcher", "examiner"}:
        statement = statement.where(
            Dataset.owner_id == current_user.id
        )

    records = db.execute(statement).all()

    return [
        DatasetProvenanceOption(
            id=snapshot_image.id,
            dataset_id=dataset.id,
            dataset_name=dataset.name,
            dataset_version_id=version.id,
            version_number=version.version_number,
            image_id=snapshot_image.image_id,
            sha256=snapshot_image.sha256,
            original_filename=snapshot_image.original_filename,
        )
        for snapshot_image, version, dataset in records
    ]


# ============================================================
# CREATE DATASET
# ============================================================

@router.post(
    "",
    response_model=DatasetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset_endpoint(
    payload: DatasetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_dataset_manager(current_user)

    try:
        for image_id in payload.image_ids:
            ensure_image_read_access(
                db,
                current_user,
                image_id,
            )

        dataset = create_dataset(
            db=db,
            user=current_user,
            name=payload.name,
            description=payload.description,
            image_ids=payload.image_ids,
        )

        version = db.scalar(
            select(DatasetVersion)
            .where(
                DatasetVersion.dataset_id == dataset.id
            )
            .order_by(
                DatasetVersion.version_number.desc()
            )
        )

        if version is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Versi awal dataset gagal dibuat.",
            )

        images = get_version_images(
            db,
            version.id,
        )

        return DatasetResponse(
            id=dataset.id,
            owner_id=dataset.owner_id,
            name=dataset.name,
            description=dataset.description,
            created_at=dataset.created_at,
            updated_at=dataset.updated_at,
            versions=[
                DatasetVersionResponse(
                    id=version.id,
                    dataset_id=version.dataset_id,
                    version_number=version.version_number,
                    changelog=version.changelog,
                    created_by_id=version.created_by_id,
                    created_at=version.created_at,
                    images=[
                        DatasetImageResponse.model_validate(item)
                        for item in images
                    ],
                )
            ],
        )

    except DatasetServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error


# ============================================================
# LIST DATASETS
# ============================================================

@router.get(
    "",
    response_model=list[DatasetListItem],
)
def list_datasets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    datasets = list(
        db.scalars(
            select(Dataset).order_by(
                Dataset.created_at.desc()
            )
        ).all()
    )

    output = []

    for dataset in datasets:
        versions = list(
            db.scalars(
                select(DatasetVersion)
                .where(
                    DatasetVersion.dataset_id == dataset.id
                )
                .order_by(
                    DatasetVersion.version_number.desc()
                )
            ).all()
        )

        if not versions:
            continue

        latest = versions[0]

        images = get_accessible_version_images(
            db,
            current_user,
            latest.id,
        )

        if current_user.role == "admin":
            visible = True

        elif current_user.role in {"researcher", "examiner"}:
            visible = dataset.owner_id == current_user.id

        else:
            visible = len(images) > 0

        if not visible:
            continue

        output.append(
            DatasetListItem(
                id=dataset.id,
                owner_id=dataset.owner_id,
                name=dataset.name,
                description=dataset.description,
                latest_version_number=latest.version_number,
                image_count=len(images),
                created_at=dataset.created_at,
            )
        )

    return output


# ============================================================
# DATASET DETAIL
# ============================================================

@router.get(
    "/{dataset_id}",
    response_model=DatasetResponse,
)
def get_dataset_detail(
    dataset_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dataset = get_dataset_or_404(
        db,
        dataset_id,
    )

    versions = list(
        db.scalars(
            select(DatasetVersion)
            .where(
                DatasetVersion.dataset_id == dataset.id
            )
            .order_by(
                DatasetVersion.version_number.desc()
            )
        ).all()
    )

    version_responses = []

    for version in versions:
        images = get_accessible_version_images(
            db,
            current_user,
            version.id,
        )

        version_responses.append(
            DatasetVersionResponse(
                id=version.id,
                dataset_id=version.dataset_id,
                version_number=version.version_number,
                changelog=version.changelog,
                created_by_id=version.created_by_id,
                created_at=version.created_at,
                images=[
                    DatasetImageResponse.model_validate(item)
                    for item in images
                ],
            )
        )

    if current_user.role == "admin":
        visible = True

    elif current_user.role in {"researcher", "examiner"}:
        visible = dataset.owner_id == current_user.id

    else:
        visible = any(
            version.images
            for version in version_responses
        )

    if not visible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Anda tidak memiliki akses ke dataset ini.",
        )

    return DatasetResponse(
        id=dataset.id,
        owner_id=dataset.owner_id,
        name=dataset.name,
        description=dataset.description,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        versions=version_responses,
    )


# ============================================================
# CREATE DATASET VERSION
# ============================================================

@router.post(
    "/{dataset_id}/versions",
    response_model=DatasetVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset_version_endpoint(
    dataset_id: UUID,
    payload: DatasetVersionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_dataset_manager(current_user)

    dataset = get_dataset_or_404(
        db,
        dataset_id,
    )

    ensure_dataset_owner(
        dataset,
        current_user,
    )

    try:
        for image_id in payload.image_ids:
            ensure_image_read_access(
                db,
                current_user,
                image_id,
            )

        version = create_dataset_version(
            db=db,
            dataset=dataset,
            user=current_user,
            image_ids=payload.image_ids,
            changelog=payload.changelog,
        )

        images = get_version_images(
            db,
            version.id,
        )

        return DatasetVersionResponse(
            id=version.id,
            dataset_id=version.dataset_id,
            version_number=version.version_number,
            changelog=version.changelog,
            created_by_id=version.created_by_id,
            created_at=version.created_at,
            images=[
                DatasetImageResponse.model_validate(item)
                for item in images
            ],
        )

    except DatasetServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error


# ============================================================
# DATASET FILE INTEGRITY VERIFICATION
# ============================================================

@router.post(
    "/{dataset_id}/versions/{version_id}/verify",
    response_model=DatasetIntegrityResponse,
)
def verify_dataset_version_endpoint(
    dataset_id: UUID,
    version_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_dataset_manager(current_user)

    dataset = get_dataset_or_404(
        db,
        dataset_id,
    )

    ensure_dataset_owner(
        dataset,
        current_user,
    )

    version = get_version_or_404(
        db,
        dataset.id,
        version_id,
    )

    if current_user.role != "admin":
        snapshot_images = get_version_images(
            db,
            version.id,
        )

        for item in snapshot_images:
            ensure_image_read_access(
                db,
                current_user,
                item.image_id,
            )

    try:
        return verify_dataset_version(
            db=db,
            dataset_id=dataset.id,
            version_id=version.id,
        )

    except DatasetServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
