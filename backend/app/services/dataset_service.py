
import hashlib
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.dataset_version_image import DatasetVersionImage
from app.models.mri_image import MRIImage
from app.models.user import User
from app.services.mri_storage_backend import read_mri_bytes


class DatasetServiceError(Exception):
    """Kesalahan umum pada pengelolaan dataset."""

    pass


class DatasetFileMissingError(DatasetServiceError):
    """File MRI tidak ditemukan di penyimpanan."""

    pass


def calculate_file_sha256(file_path: str) -> str:
    """
    Menghitung SHA-256 file MRI dari local storage atau Blomp S3.

    File dibaca melalui storage backend sehingga fungsi ini
    tidak bergantung pada lokasi penyimpanan fisik.
    """

    if not file_path:
        raise DatasetFileMissingError(
            "Lokasi file MRI tidak tersedia."
        )

    digest = hashlib.sha256()

    try:
        file_bytes = read_mri_bytes(file_path)

        if not file_bytes:
            raise DatasetServiceError(
                "File MRI kosong dan tidak dapat diverifikasi."
            )

        # Hash menggunakan chunk agar proses hashing tetap terkontrol.
        view = memoryview(file_bytes)
        chunk_size = 1024 * 1024

        for offset in range(0, len(view), chunk_size):
            digest.update(
                view[offset:offset + chunk_size]
            )

    except FileNotFoundError as exc:
        raise DatasetFileMissingError(
            "File MRI tidak ditemukan di penyimpanan."
        ) from exc

    except DatasetServiceError:
        raise

    except (OSError, RuntimeError, ValueError) as exc:
        raise DatasetServiceError(
            "File MRI tidak dapat dibaca atau penyimpanan "
            "tidak dapat diakses."
        ) from exc

    return digest.hexdigest()


def create_dataset_snapshot(
    db: Session,
    dataset: Dataset,
    user: User,
    image_ids: list[UUID],
    changelog: str | None = None,
) -> DatasetVersion:
    """
    Membuat snapshot dataset historis.

    Setiap MRI disimpan bersama:
    - SHA-256 checksum
    - Nama file asli
    - Ukuran file
    - Dimensi gambar
    - Posisi dalam dataset
    """

    if not image_ids:
        raise DatasetServiceError(
            "Dataset harus memiliki minimal satu MRI."
        )

    normalized_ids = list(dict.fromkeys(image_ids))

    if len(normalized_ids) != len(image_ids):
        raise DatasetServiceError(
            "Daftar MRI mengandung ID duplikat."
        )

    # Mengunci dataset untuk mencegah bentrok nomor versi.
    locked_dataset = db.scalar(
        select(Dataset)
        .where(Dataset.id == dataset.id)
        .with_for_update()
    )

    if locked_dataset is None:
        raise DatasetServiceError(
            "Dataset tidak ditemukan."
        )

    images = list(
        db.scalars(
            select(MRIImage).where(
                MRIImage.id.in_(normalized_ids)
            )
        ).all()
    )

    image_map = {
        image.id: image
        for image in images
    }

    if len(image_map) != len(normalized_ids):
        raise DatasetServiceError(
            "Satu atau lebih MRI tidak ditemukan."
        )

    current_version = db.scalar(
        select(
            func.max(DatasetVersion.version_number)
        ).where(
            DatasetVersion.dataset_id == dataset.id
        )
    )

    next_version = (current_version or 0) + 1

    version = DatasetVersion(
        dataset_id=dataset.id,
        version_number=next_version,
        changelog=changelog,
        created_by_id=user.id,
    )

    db.add(version)
    db.flush()

    for position, image_id in enumerate(
        normalized_ids,
        start=1,
    ):
        image = image_map[image_id]

        checksum = calculate_file_sha256(
            image.file_path
        )

        # Simpan checksum terbaru pada data MRI utama.
        image.sha256 = checksum

        snapshot_image = DatasetVersionImage(
            dataset_version_id=version.id,
            image_id=image.id,
            sha256=checksum,
            original_filename=image.original_filename,
            file_size=image.file_size,
            width=image.width,
            height=image.height,
            position=position,
        )

        db.add(snapshot_image)

    return version


def create_dataset(
    db: Session,
    user: User,
    name: str,
    description: str | None,
    image_ids: list[UUID],
) -> Dataset:
    """
    Membuat dataset beserta versi pertamanya.
    """

    dataset = Dataset(
        owner_id=user.id,
        name=name.strip(),
        description=description,
    )

    try:
        db.add(dataset)
        db.flush()

        create_dataset_snapshot(
            db=db,
            dataset=dataset,
            user=user,
            image_ids=image_ids,
            changelog="Initial dataset version",
        )

        db.commit()
        db.refresh(dataset)

        return dataset

    except Exception:
        db.rollback()
        raise


def create_dataset_version(
    db: Session,
    dataset: Dataset,
    user: User,
    image_ids: list[UUID],
    changelog: str | None,
) -> DatasetVersion:
    """
    Membuat versi baru tanpa mengubah snapshot sebelumnya.
    """

    try:
        version = create_dataset_snapshot(
            db=db,
            dataset=dataset,
            user=user,
            image_ids=image_ids,
            changelog=changelog,
        )

        db.commit()
        db.refresh(version)

        return version

    except Exception:
        db.rollback()
        raise


def verify_dataset_version(
    db: Session,
    dataset_id: UUID,
    version_id: UUID,
) -> dict:
    """
    Memverifikasi integritas file MRI menggunakan SHA-256.

    Status:
    - matched
    - mismatched
    - missing
    - unverifiable

    Pemeriksaan tidak mengubah snapshot.
    """

    version = db.scalar(
        select(DatasetVersion).where(
            DatasetVersion.id == version_id,
            DatasetVersion.dataset_id == dataset_id,
        )
    )

    if version is None:
        raise DatasetServiceError(
            "Versi dataset tidak ditemukan."
        )

    snapshot_records = db.execute(
        select(
            DatasetVersionImage,
            MRIImage,
        )
        .outerjoin(
            MRIImage,
            MRIImage.id == DatasetVersionImage.image_id,
        )
        .where(
            DatasetVersionImage.dataset_version_id
            == version.id
        )
        .order_by(
            DatasetVersionImage.position.asc()
        )
    ).all()

    if not snapshot_records:
        raise DatasetServiceError(
            "Versi dataset tidak memiliki snapshot MRI."
        )

    results: list[dict] = []

    summary = {
        "total": 0,
        "matched": 0,
        "mismatched": 0,
        "missing": 0,
        "unverifiable": 0,
    }

    for snapshot, image in snapshot_records:
        summary["total"] += 1

        stored_checksum = snapshot.sha256
        actual_checksum = None

        result = {
            "image_id": str(snapshot.image_id),
            "original_filename": snapshot.original_filename,
            "position": snapshot.position,
            "stored_checksum": stored_checksum,
            "actual_checksum": None,
            "status": None,
            "message": None,
        }

        if image is None:
            file_status = "missing"
            message = "Record MRI tidak ditemukan."

        elif not stored_checksum:
            file_status = "unverifiable"
            message = "Checksum snapshot tidak tersedia."

        elif not image.file_path:
            file_status = "missing"
            message = "Lokasi file MRI tidak tersedia."

        else:
            try:
                actual_checksum = calculate_file_sha256(
                    image.file_path
                )

                result["actual_checksum"] = actual_checksum

                if actual_checksum == stored_checksum:
                    file_status = "matched"
                    message = "Integritas file terverifikasi."

                else:
                    file_status = "mismatched"
                    message = (
                        "Checksum berbeda. File mungkin telah berubah."
                    )

            except DatasetFileMissingError as exc:
                file_status = "missing"
                message = str(exc)

            except DatasetServiceError as exc:
                file_status = "unverifiable"
                message = str(exc)

        result["status"] = file_status
        result["message"] = message

        summary[file_status] += 1
        results.append(result)

    integrity_ok = (
        summary["total"] > 0
        and summary["matched"] == summary["total"]
    )

    return {
        "dataset_id": str(dataset_id),
        "version_id": str(version.id),
        "version_number": version.version_number,
        "verified_at": datetime.now(timezone.utc),
        "integrity_ok": integrity_ok,
        "summary": summary,
        "files": results,
    }
