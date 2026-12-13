
import base64
import binascii
import copy
import io
import uuid

from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings

from app.models.mri_image import MRIImage
from app.models.segmentation_result import SegmentationResult
from app.models.segmentation_version import SegmentationVersion
from app.models.dataset import Dataset
from app.models.dataset_version import DatasetVersion
from app.models.dataset_version_image import DatasetVersionImage
from app.models.user import User

from app.schemas.segmentation import (
    SegmentationCreate,
    SegmentationUpdate,
)

from app.services.storage_service import (
    store_object_bytes,
    read_object_bytes,
    delete_object,
)


# ============================================================
# STORAGE CONFIGURATION
# ============================================================

# Dipertahankan untuk kompatibilitas dengan kode lama.
# Penyimpanan mask baru menggunakan storage_service.
SEGMENTATION_STORAGE_DIR = (
    Path(settings.storage_path) / "segmentations"
)

SEGMENTATION_NAMESPACE = "segmentations"

VALID_MASK_LABELS = [0, 1, 2, 3]


# ============================================================
# MASK VALIDATION
# ============================================================

def decode_and_validate_mask(
    encoded: str,
    expected_width: int,
    expected_height: int,
) -> np.ndarray:
    """
    Decode PNG Base64 dan validasi dimensi mask.

    Label:
        0 = Background
        1 = Glioma
        2 = Meningioma
        3 = Pituitary
    """

    if not encoded:
        raise ValueError(
            "Data mask tidak boleh kosong."
        )

    if expected_width <= 0 or expected_height <= 0:
        raise ValueError(
            "Dimensi MRI tidak valid."
        )

    if encoded.startswith("data:image/"):
        try:
            header, encoded = encoded.split(",", 1)

            if ";base64" not in header.lower():
                raise ValueError(
                    "Mask data URI harus menggunakan Base64."
                )

        except ValueError as error:
            raise ValueError(
                "Format data URI mask tidak valid."
            ) from error

    try:
        raw = base64.b64decode(
            encoded,
            validate=True,
        )

    except (binascii.Error, ValueError) as error:
        raise ValueError(
            "Mask Base64 tidak valid."
        ) from error

    try:
        with Image.open(io.BytesIO(raw)) as image:

            if image.format != "PNG":
                raise ValueError(
                    "Mask harus berformat PNG."
                )

            image.load()

            mask = np.asarray(
                image.convert("L"),
                dtype=np.uint8,
            )

    except (
        UnidentifiedImageError,
        OSError,
    ) as error:
        raise ValueError(
            "File mask PNG tidak dapat dibaca."
        ) from error

    if mask.shape != (
        expected_height,
        expected_width,
    ):
        raise ValueError(
            "Dimensi mask tidak sesuai dengan gambar MRI. "
            f"Mask: {mask.shape[1]}x{mask.shape[0]}, "
            f"MRI: {expected_width}x{expected_height}."
        )

    if not np.isin(
        mask,
        VALID_MASK_LABELS,
    ).all():
        raise ValueError(
            "Mask harus menggunakan label kelas "
            "0, 1, 2, atau 3."
        )

    return mask


# ============================================================
# MASK ENCODING
# ============================================================

def encode_mask(mask: np.ndarray) -> str:
    """
    Encode array mask menjadi PNG Base64.

    Output:
        Base64 string tanpa data URI prefix.
    """

    if not isinstance(mask, np.ndarray):
        raise TypeError(
            "Mask harus berupa numpy.ndarray."
        )

    if mask.ndim != 2:
        raise ValueError(
            "Mask harus berupa array 2D."
        )

    if not np.isin(
        mask,
        VALID_MASK_LABELS,
    ).all():
        raise ValueError(
            "Mask memiliki label kelas yang tidak valid."
        )

    buffer = io.BytesIO()

    image = Image.fromarray(
        mask.astype(np.uint8),
        mode="L",
    )

    image.save(
        buffer,
        format="PNG",
        optimize=True,
    )

    return base64.b64encode(
        buffer.getvalue()
    ).decode("utf-8")


# ============================================================
# MASK STORAGE
# ============================================================

def save_mask_file(mask: np.ndarray) -> str:
    """
    Menyimpan segmentation mask sebagai PNG.

    Storage backend:
        - local
        - blomp

    Lokasi penyimpanan ditentukan oleh konfigurasi
    MRI_STORAGE_BACKEND.

    Returns:
        URI storage, bukan path filesystem.
    """

    if not isinstance(mask, np.ndarray):
        raise TypeError(
            "Mask harus berupa numpy.ndarray."
        )

    if mask.ndim != 2:
        raise ValueError(
            "Mask harus berupa array 2D."
        )

    if not np.isin(
        mask,
        VALID_MASK_LABELS,
    ).all():
        raise ValueError(
            "Mask hanya boleh menggunakan label "
            "0, 1, 2, atau 3."
        )

    buffer = io.BytesIO()

    image = Image.fromarray(
        mask.astype(np.uint8),
        mode="L",
    )

    image.save(
        buffer,
        format="PNG",
        optimize=True,
    )

    filename = f"{uuid.uuid4().hex}.png"

    return store_object_bytes(
        content=buffer.getvalue(),
        namespace=SEGMENTATION_NAMESPACE,
        filename=filename,
        mime_type="image/png",
    )


def read_mask_file(mask_path: str) -> str:
    """
    Membaca segmentation mask dari local storage
    atau Blomp.

    Mendukung:
        - blomp:// URI
        - local:// URI
        - legacy absolute local path

    Returns:
        PNG Base64 tanpa data URI prefix.
    """

    if not mask_path:
        raise ValueError(
            "Lokasi mask tidak tersedia."
        )

    content = read_object_bytes(mask_path)

    try:
        with Image.open(
            io.BytesIO(content)
        ) as image:

            if image.format != "PNG":
                raise ValueError(
                    "File segmentation mask harus berformat PNG."
                )

            image.load()

            mask = np.asarray(
                image.convert("L"),
                dtype=np.uint8,
            )

    except (
        UnidentifiedImageError,
        OSError,
    ) as error:
        raise ValueError(
            "File segmentation mask tidak dapat dibaca."
        ) from error

    if not np.isin(
        mask,
        VALID_MASK_LABELS,
    ).all():
        raise ValueError(
            "File segmentation mask memiliki "
            "label kelas tidak valid."
        )

    return encode_mask(mask)


def _delete_mask_file(
    mask_path: str | None,
) -> None:
    """
    Menghapus mask yang baru dibuat ketika
    transaksi database gagal.

    Mendukung local storage dan Blomp.

    Error cleanup tidak boleh menutupi error utama.
    """

    if not mask_path:
        return

    try:
        delete_object(mask_path)

    except Exception:
        # Jangan menutupi exception utama dari transaksi.
        pass


# ============================================================
# DATASET PROVENANCE
# ============================================================

def attach_dataset_provenance(
    db: Session,
    user: User,
    image_id,
    dataset_version_image_id,
    parameters: dict | None,
) -> dict:
    """
    Menambahkan satu sumber dataset yang dipilih
    secara eksplisit ke parameter hasil segmentasi.

    Jika dataset_version_image_id tidak diberikan,
    provenance disimpan sebagai None.

    Researcher hanya dapat menggunakan dataset miliknya.
    Admin dapat menggunakan dataset yang dapat diakses
    melalui pemeriksaan akses pada route.
    """

    output = copy.deepcopy(
        parameters or {}
    )

    # Jangan menerima provenance buatan frontend.
    output.pop(
        "dataset_provenance",
        None,
    )

    if dataset_version_image_id is None:
        output["dataset_provenance"] = None
        return output

    record = db.execute(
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
            DatasetVersionImage.id
            == dataset_version_image_id,
            DatasetVersionImage.image_id
            == image_id,
        )
    ).one_or_none()

    if record is None:
        raise ValueError(
            "Snapshot dataset tidak ditemukan "
            "atau tidak berisi MRI yang dipilih."
        )

    snapshot_image, version, dataset = record

    if (
        user.role in {"researcher", "examiner"}
        and dataset.owner_id != user.id
    ):
        raise PermissionError(
            "Anda tidak memiliki akses ke dataset tersebut."
        )

    output["dataset_provenance"] = {
        "dataset_version_image_id": str(
            snapshot_image.id
        ),
        "dataset_version_id": str(
            version.id
        ),
        "dataset_id": str(
            dataset.id
        ),
        "dataset_name": dataset.name,
        "version_number": version.version_number,
        "sha256": snapshot_image.sha256,
        "original_filename": snapshot_image.original_filename,
    }

    return output


def _preserve_dataset_provenance(
    previous_parameters: dict | None,
    updated_parameters: dict | None,
) -> dict:
    """
    Mempertahankan provenance ketika hasil segmentasi diedit.

    Provenance tidak dihitung ulang karena hasil segmentasi
    harus tetap merujuk ke snapshot dataset asalnya.
    """

    output = copy.deepcopy(
        updated_parameters or {}
    )

    previous = previous_parameters or {}

    previous_provenance = previous.get(
        "dataset_provenance"
    )

    # Abaikan provenance yang dikirim frontend.
    output.pop(
        "dataset_provenance",
        None,
    )

    if previous_provenance is not None:
        output["dataset_provenance"] = copy.deepcopy(
            previous_provenance
        )
    else:
        output["dataset_provenance"] = None

    return output


# ============================================================
# SEGMENTATION VERSION SNAPSHOT
# ============================================================

def _create_version_snapshot(
    result: SegmentationResult,
    user: User,
) -> SegmentationVersion:
    """
    Membuat snapshot permanen dari versi mask.

    Statistik dan parameter disalin agar snapshot
    tidak bergantung pada perubahan object terbaru.

    Mask snapshot menggunakan URI storage yang sama
    dengan versi hasil segmentasi saat dibuat.
    """

    return SegmentationVersion(
        segmentation_result_id=result.id,
        version_number=result.version,
        mask_path=result.mask_path,
        class_statistics=copy.deepcopy(
            result.class_statistics
        ),
        parameters=copy.deepcopy(
            result.parameters
        ),
        created_by_id=user.id,
    )


# ============================================================
# DATABASE QUERIES
# ============================================================

def get_mri_image(
    db: Session,
    image_id,
) -> MRIImage | None:
    """
    Mengambil MRI image berdasarkan ID.
    """

    return db.scalar(
        select(MRIImage).where(
            MRIImage.id == image_id
        )
    )


def get_segmentation_result(
    db: Session,
    result_id,
) -> SegmentationResult | None:
    """
    Mengambil hasil segmentasi berdasarkan ID.
    """

    return db.scalar(
        select(SegmentationResult).where(
            SegmentationResult.id == result_id
        )
    )


# ============================================================
# CREATE SEGMENTATION
# ============================================================

def create_segmentation(
    db: Session,
    user: User,
    payload: SegmentationCreate,
) -> SegmentationResult:
    """
    Membuat hasil segmentasi baru sekaligus
    menyimpan snapshot versi pertama dan provenance dataset.

    Proses:
        1. Validasi MRI.
        2. Validasi mask.
        3. Validasi dataset provenance.
        4. Simpan mask ke object storage.
        5. Buat SegmentationResult.
        6. Buat SegmentationVersion.
        7. Commit transaksi database.
    """

    # --------------------------------------------------------
    # 1. Validate MRI
    # --------------------------------------------------------

    mri = get_mri_image(
        db=db,
        image_id=payload.image_id,
    )

    if mri is None:
        raise LookupError(
            "MRI image tidak ditemukan."
        )

    if not mri.width or not mri.height:
        raise ValueError(
            "Dimensi gambar MRI belum tersedia."
        )

    # --------------------------------------------------------
    # 2. Validate mask
    # --------------------------------------------------------

    mask = decode_and_validate_mask(
        payload.mask_png_base64,
        expected_width=mri.width,
        expected_height=mri.height,
    )

    # --------------------------------------------------------
    # 3. Validate dataset provenance
    # --------------------------------------------------------

    parameters = attach_dataset_provenance(
        db=db,
        user=user,
        image_id=mri.id,
        dataset_version_image_id=(
            payload.dataset_version_image_id
        ),
        parameters=payload.parameters,
    )

    # --------------------------------------------------------
    # 4. Store mask
    # --------------------------------------------------------

    mask_path = save_mask_file(mask)

    committed = False

    try:

        # ----------------------------------------------------
        # 5. Create segmentation result
        # ----------------------------------------------------

        result = SegmentationResult(
            image_id=mri.id,
            created_by_id=user.id,
            model_name=payload.model_name,
            result_type=payload.result_type,
            mask_path=mask_path,
            class_statistics=copy.deepcopy(
                payload.class_statistics
            ),
            parameters=parameters,
            inference_time_ms=payload.inference_time_ms,
            confidence=payload.confidence,
            version=1,
        )

        db.add(result)

        # Membuat ID tersedia sebelum membuat snapshot.
        db.flush()

        # ----------------------------------------------------
        # 6. Create first version snapshot
        # ----------------------------------------------------

        snapshot = _create_version_snapshot(
            result=result,
            user=user,
        )

        db.add(snapshot)

        # ----------------------------------------------------
        # 7. Commit transaction
        # ----------------------------------------------------

        db.commit()
        committed = True

        db.refresh(result)

    except Exception:

        db.rollback()

        if not committed:
            _delete_mask_file(mask_path)

        raise

    return result


# ============================================================
# LIST SEGMENTATION RESULTS
# ============================================================

def list_segmentation_results(
    db: Session,
    image_id,
) -> list[SegmentationResult]:
    """
    Mengambil seluruh hasil segmentasi untuk satu MRI.

    Urutan:
        Terbaru ke terlama.
    """

    return list(
        db.scalars(
            select(SegmentationResult)
            .where(
                SegmentationResult.image_id == image_id
            )
            .order_by(
                SegmentationResult.created_at.desc()
            )
        ).all()
    )


# ============================================================
# UPDATE SEGMENTATION
# ============================================================

def update_segmentation(
    db: Session,
    result: SegmentationResult,
    payload: SegmentationUpdate,
    user: User,
) -> SegmentationResult:
    """
    Memperbarui mask dan menyimpan snapshot versi baru.

    Record dikunci selama transaksi untuk mencegah
    dua proses update menghasilkan nomor versi sama.

    File mask versi sebelumnya tidak dihapus.

    Dataset provenance asli dipertahankan dan tidak
    dihitung ulang ketika hasil segmentasi diedit.

    Proses:
        1. Lock segmentation result.
        2. Validasi MRI.
        3. Validasi mask baru.
        4. Pertahankan dataset provenance.
        5. Simpan mask baru.
        6. Update SegmentationResult.
        7. Buat SegmentationVersion baru.
        8. Commit transaksi.
    """

    # --------------------------------------------------------
    # 1. Lock segmentation result
    # --------------------------------------------------------

    locked_result = db.scalar(
        select(SegmentationResult)
        .where(
            SegmentationResult.id == result.id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True,
        )
    )

    if locked_result is None:
        raise LookupError(
            "Hasil segmentasi tidak ditemukan."
        )

    # --------------------------------------------------------
    # 2. Validate MRI
    # --------------------------------------------------------

    mri = get_mri_image(
        db=db,
        image_id=locked_result.image_id,
    )

    if mri is None:
        raise LookupError(
            "MRI image tidak ditemukan."
        )

    if not mri.width or not mri.height:
        raise ValueError(
            "Dimensi gambar MRI belum tersedia."
        )

    # --------------------------------------------------------
    # 3. Validate new mask
    # --------------------------------------------------------

    mask = decode_and_validate_mask(
        payload.mask_png_base64,
        expected_width=mri.width,
        expected_height=mri.height,
    )

    # --------------------------------------------------------
    # 4. Preserve dataset provenance
    # --------------------------------------------------------

    updated_parameters = _preserve_dataset_provenance(
        previous_parameters=locked_result.parameters,
        updated_parameters=payload.parameters,
    )

    # --------------------------------------------------------
    # 5. Store new mask
    # --------------------------------------------------------

    new_mask_path = save_mask_file(mask)

    committed = False

    try:

        # ----------------------------------------------------
        # 6. Update segmentation result
        # ----------------------------------------------------

        locked_result.mask_path = new_mask_path

        locked_result.result_type = "edited"

        locked_result.class_statistics = copy.deepcopy(
            payload.class_statistics
        )

        locked_result.parameters = updated_parameters

        locked_result.version += 1

        # ----------------------------------------------------
        # 7. Create immutable version snapshot
        # ----------------------------------------------------

        snapshot = _create_version_snapshot(
            result=locked_result,
            user=user,
        )

        db.add(snapshot)

        # ----------------------------------------------------
        # 8. Commit transaction
        # ----------------------------------------------------

        db.commit()
        committed = True

        db.refresh(locked_result)

    except Exception:

        db.rollback()

        # Hanya hapus file baru jika transaksi gagal.
        # File versi sebelumnya tetap dipertahankan.
        if not committed:
            _delete_mask_file(new_mask_path)

        raise

    return locked_result
