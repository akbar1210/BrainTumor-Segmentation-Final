from __future__ import annotations

import base64
import binascii
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.services.mri_storage_backend import read_mri_bytes


SUPPORTED_FORMATS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}

MAX_IMAGE_PIXELS = 40_000_000

SUPPORTED_PROFILES = {
    "research",
    "attention_unet",
    "yolo11_seg",
}

SUPPORTED_NORMALIZATIONS = {
    "none",
    "minmax",
    "zscore",
    "percentile",
}

SUPPORTED_CONTRAST = {
    "none",
    "clahe",
}

SUPPORTED_DENOISE = {
    "none",
    "gaussian",
    "median",
}


# ============================================================
# OPENCV HELPER
# ============================================================

def _get_cv2():
    """
    Import OpenCV only when research preprocessing needs it.
    """

    try:
        import cv2

        return cv2

    except ImportError as error:
        raise RuntimeError(
            "OpenCV belum terpasang. "
            "Jalankan: pip install opencv-python-headless"
        ) from error


# ============================================================
# LOAD MRI
# ============================================================

def load_mri_image(
    file_path: str | Path,
) -> tuple[np.ndarray, int, int]:
    """
    Load MRI 2D as RGB uint8 and return original dimensions.

    Storage is accessed through read_mri_bytes(), so the
    processing pipeline does not depend on local file paths.

    Supported formats:
        PNG, JPG, JPEG, WEBP, BMP, TIFF

    Supported storage:
        Blomp URI
        Local URI, if supported by the storage backend
    """

    location = str(file_path)

    suffix = Path(location).suffix.lower()

    if suffix not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Format MRI tidak didukung: {suffix}"
        )

    try:
        image_bytes = read_mri_bytes(location)

        if not image_bytes:
            raise ValueError(
                "File MRI kosong."
            )

        with Image.open(BytesIO(image_bytes)) as source:
            if getattr(source, "n_frames", 1) != 1:
                raise ValueError(
                    "Gambar multi-frame/animasi tidak didukung "
                    "sebagai MRI 2D."
                )

            # Honor camera/scanner orientation metadata before
            # inference.
            source = ImageOps.exif_transpose(source)
            width, height = source.size

            if width < 1 or height < 1:
                raise ValueError("Ukuran gambar MRI tidak valid.")
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError(
                    "Dimensi gambar terlalu besar. "
                    f"Maksimum {MAX_IMAGE_PIXELS:,} piksel."
                )

            source.load()
            if source.mode in {"P", "CMYK", "YCbCr", "LAB"}:
                source = source.convert("RGB")
            raw = np.asarray(source)

            # Pillow's direct convert('RGB') can clip 16-bit/integer
            # MRI grayscale values. Scale non-8-bit scalar images
            # using a robust display window while leaving ordinary
            # uint8 RGB unchanged.
            if raw.ndim == 2 or (
                raw.ndim == 3 and raw.shape[-1] == 1
            ):
                plane_raw = np.asarray(raw.squeeze())
                if plane_raw.dtype == np.uint8:
                    # Preserve the training-time intensity scale
                    # for ordinary 8-bit grayscale scans; do not
                    # auto-contrast them.
                    display = plane_raw.copy()
                else:
                    plane = np.asarray(
                        plane_raw, dtype=np.float32
                    )
                    finite = np.isfinite(plane)
                    if not finite.any():
                        raise ValueError(
                            "Citra MRI tidak memiliki "
                            "intensitas finite."
                        )
                    lo, hi = np.percentile(
                        plane[finite], [0.5, 99.5]
                    )
                    if hi <= lo:
                        lo = float(np.min(plane[finite]))
                        hi = float(np.max(plane[finite]))
                    if hi <= lo:
                        display = np.zeros(
                            plane.shape, dtype=np.uint8
                        )
                    else:
                        display = np.clip(
                            (plane - lo)
                            * (255.0 / (hi - lo)),
                            0,
                            255,
                        )
                        display[~finite] = 0
                        display = display.astype(np.uint8)
                rgb = np.repeat(display[..., None], 3, axis=2)
            elif raw.ndim == 3 and raw.shape[-1] >= 3:
                rgb_data = raw[..., :3]
                if rgb_data.dtype != np.uint8:
                    rgb_float = np.asarray(
                        rgb_data, dtype=np.float32
                    )
                    finite = np.isfinite(rgb_float)
                    if not finite.all():
                        rgb_float = np.where(
                            finite, rgb_float, 0.0
                        )
                    lo, hi = np.percentile(
                        rgb_float, [0.5, 99.5]
                    )
                    if hi <= lo:
                        rgb = np.zeros(
                            rgb_float.shape, dtype=np.uint8
                        )
                    else:
                        rgb = np.clip(
                            (rgb_float - lo)
                            * (255.0 / (hi - lo)),
                            0,
                            255,
                        ).astype(np.uint8)
                else:
                    rgb = rgb_data.copy()
            else:
                rgb = np.asarray(
                    source.convert("RGB"), dtype=np.uint8
                ).copy()

    except FileNotFoundError:
        raise

    except ValueError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
    ) as error:
        raise ValueError(
            f"Gagal membaca gambar MRI: {error}"
        ) from error

    if (
        rgb.ndim != 3
        or rgb.shape[2] != 3
    ):
        raise ValueError(
            "Gambar MRI harus memiliki 3 channel RGB."
        )

    height, width = rgb.shape[:2]

    return rgb, width, height


# ============================================================
# IMAGE VALIDATION
# ============================================================

def _validate_rgb_image(
    rgb_image: np.ndarray,
) -> None:
    """
    Validate a 2D RGB image.
    """

    if not isinstance(rgb_image, np.ndarray):
        raise ValueError(
            "Input gambar harus berupa NumPy array."
        )

    if (
        rgb_image.ndim != 3
        or rgb_image.shape[2] != 3
        or rgb_image.shape[0] < 1
        or rgb_image.shape[1] < 1
    ):
        raise ValueError(
            "Input harus berupa gambar RGB 2D dengan 3 channel."
        )

    if not np.issubdtype(
        rgb_image.dtype,
        np.number,
    ):
        raise ValueError(
            "Data gambar harus berupa data numerik."
        )

    if not np.isfinite(rgb_image).all():
        raise ValueError(
            "Gambar mengandung nilai NaN atau infinity."
        )


def _validate_mask(
    mask: np.ndarray,
) -> None:
    """
    Validate a 2D semantic segmentation mask.

    Mask values must be integer values between 0 and 255.
    This preserves semantic class IDs.
    """

    if not isinstance(mask, np.ndarray):
        raise ValueError(
            "Mask harus berupa NumPy array."
        )

    if (
        mask.ndim != 2
        or mask.shape[0] < 1
        or mask.shape[1] < 1
    ):
        raise ValueError(
            "Mask harus berupa array 2D yang valid."
        )

    if not np.issubdtype(
        mask.dtype,
        np.integer,
    ):
        raise ValueError(
            "Mask harus menggunakan nilai integer."
        )

    if (
        mask.min() < 0
        or mask.max() > 255
    ):
        raise ValueError(
            "Nilai mask harus berada antara 0 dan 255."
        )


# ============================================================
# ATTENTION U-NET PREPROCESSING
# ============================================================

def preprocess_attention_unet(
    rgb_image: np.ndarray,
    input_size: int = 512,
) -> np.ndarray:
    """
    Attention U-Net preprocessing pipeline.

    Pipeline:
        1. RGB
        2. Resize bilinear
        3. float32
        4. Normalize /255

    Output:
        (1, input_size, input_size, 3)

    The output is a model input tensor.
    """

    _validate_rgb_image(rgb_image)

    if not 32 <= input_size <= 2048:
        raise ValueError(
            "Ukuran input Attention U-Net harus "
            "32 sampai 2048 piksel."
        )

    image = Image.fromarray(
        np.clip(
            rgb_image,
            0,
            255,
        ).astype(np.uint8)
    )

    image = image.resize(
        (input_size, input_size),
        Image.Resampling.BILINEAR,
    )

    array = np.asarray(
        image,
        dtype=np.float32,
    ) / 255.0

    return np.expand_dims(
        array,
        axis=0,
    )


# ============================================================
# IMAGE NORMALIZATION
# ============================================================

def _normalize_image(
    image: np.ndarray,
    method: str,
) -> np.ndarray:
    """
    Normalize image for research preview.

    Methods:
        none
        minmax
        zscore
        percentile

    Output:
        uint8 RGB image.
    """

    if method not in SUPPORTED_NORMALIZATIONS:
        raise ValueError(
            f"Metode normalisasi tidak dikenal: {method}"
        )

    data = image.astype(np.float32)

    if method == "none":
        return np.clip(
            data,
            0,
            255,
        ).astype(np.uint8)

    if method == "minmax":

        low = data.min(
            axis=(0, 1),
            keepdims=True,
        )

        high = data.max(
            axis=(0, 1),
            keepdims=True,
        )

        span = high - low

        normalized = np.divide(
            (data - low) * 255.0,
            span,
            out=np.zeros_like(data),
            where=span > 0,
        )

        return np.clip(
            normalized,
            0,
            255,
        ).astype(np.uint8)

    if method == "zscore":

        mean = data.mean(
            axis=(0, 1),
            keepdims=True,
        )

        std = data.std(
            axis=(0, 1),
            keepdims=True,
        )

        safe_std = np.where(
            std > 1e-6,
            std,
            1.0,
        )

        z = (data - mean) / safe_std

        display = (
            (np.clip(z, -3.0, 3.0) + 3.0)
            / 6.0
        ) * 255.0

        return np.clip(
            display,
            0,
            255,
        ).astype(np.uint8)

    if method == "percentile":

        low = np.percentile(
            data,
            1,
            axis=(0, 1),
            keepdims=True,
        )

        high = np.percentile(
            data,
            99,
            axis=(0, 1),
            keepdims=True,
        )

        span = high - low

        normalized = np.divide(
            (data - low) * 255.0,
            span,
            out=np.zeros_like(data),
            where=span > 1e-6,
        )

        return np.clip(
            normalized,
            0,
            255,
        ).astype(np.uint8)

    raise ValueError(
        f"Metode normalisasi tidak dikenal: {method}"
    )


# ============================================================
# RESEARCH PARAMETER VALIDATION
# ============================================================

def _validate_research_parameters(
    *,
    normalization: str,
    contrast: str,
    denoise: str,
    resize_width: int | None,
    resize_height: int | None,
    denoise_kernel_size: int,
) -> None:
    """
    Validate custom research preprocessing parameters.
    """

    if normalization not in SUPPORTED_NORMALIZATIONS:
        raise ValueError(
            "Metode normalisasi tidak didukung."
        )

    if contrast not in SUPPORTED_CONTRAST:
        raise ValueError(
            "Metode peningkatan kontras tidak didukung."
        )

    if denoise not in SUPPORTED_DENOISE:
        raise ValueError(
            "Metode denoising tidak didukung."
        )

    if (
        denoise_kernel_size < 3
        or denoise_kernel_size > 31
        or denoise_kernel_size % 2 == 0
    ):
        raise ValueError(
            "Kernel denoising harus bilangan ganjil "
            "antara 3 dan 31."
        )

    if (
        resize_width is None
    ) != (
        resize_height is None
    ):
        raise ValueError(
            "Lebar dan tinggi resize harus diisi bersamaan."
        )

    if resize_width is not None:

        if not 32 <= resize_width <= 2048:
            raise ValueError(
                "Lebar resize harus antara 32 dan 2048 piksel."
            )

    if resize_height is not None:

        if not 32 <= resize_height <= 2048:
            raise ValueError(
                "Tinggi resize harus antara 32 dan 2048 piksel."
            )


# ============================================================
# MRI PREPROCESSING PREVIEW
# ============================================================

def process_mri_preview(
    rgb_image: np.ndarray,
    *,
    profile: str = "research",
    normalization: str = "none",
    contrast: str = "none",
    denoise: str = "none",
    grayscale: bool = False,
    resize_width: int | None = None,
    resize_height: int | None = None,
    denoise_kernel_size: int = 5,
    attention_input_size: int = 512,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Generate a non-destructive 2D MRI preprocessing preview.

    Profiles:
        research
        attention_unet
        yolo11_seg

    The original MRI is never modified.

    Important:
        The Attention U-Net preview is reconstructed from
        its model input tensor for display.

        The YOLO preview remains the original RGB image.
        Ultralytics handles its own inference preprocessing.
    """

    _validate_rgb_image(rgb_image)

    original_height, original_width = rgb_image.shape[:2]

    if profile not in SUPPORTED_PROFILES:
        raise ValueError(
            "Profil preprocessing tidak dikenal."
        )

    # --------------------------------------------------------
    # ATTENTION U-NET PROFILE
    # --------------------------------------------------------

    if profile == "attention_unet":

        if any(
            (
                normalization != "none",
                contrast != "none",
                denoise != "none",
                grayscale,
                resize_width is not None,
                resize_height is not None,
            )
        ):
            raise ValueError(
                "Transformasi kustom tidak diperbolehkan "
                "pada profile Attention U-Net."
            )

        tensor = preprocess_attention_unet(
            rgb_image,
            attention_input_size,
        )

        preview = np.clip(
            tensor[0] * 255.0,
            0,
            255,
        ).astype(np.uint8)

        return preview, {
            "profile": profile,
            "original_width": original_width,
            "original_height": original_height,
            "processed_width": attention_input_size,
            "processed_height": attention_input_size,
            "channels": 3,
            "dtype": "float32 model tensor",
            "preview_dtype": "uint8",
            "normalization": "RGB float32 /255",
            "resize": (
                f"{attention_input_size}x"
                f"{attention_input_size}, bilinear"
            ),
            "operations": [
                "RGB",
                "bilinear resize",
                "float32",
                "/255",
            ],
            "note": (
                "Preview uint8 direkonstruksi dari tensor "
                "float32 untuk ditampilkan. Inferensi tetap "
                "menggunakan pipeline Attention U-Net."
            ),
        }

    # --------------------------------------------------------
    # YOLO11-SEG PROFILE
    # --------------------------------------------------------

    if profile == "yolo11_seg":

        if any(
            (
                normalization != "none",
                contrast != "none",
                denoise != "none",
                grayscale,
                resize_width is not None,
                resize_height is not None,
            )
        ):
            raise ValueError(
                "Transformasi kustom tidak diperbolehkan "
                "pada profile YOLO11-Seg."
            )

        preview = np.ascontiguousarray(
            rgb_image.copy()
        )

        return preview, {
            "profile": profile,
            "original_width": original_width,
            "original_height": original_height,
            "processed_width": original_width,
            "processed_height": original_height,
            "channels": 3,
            "dtype": "uint8",
            "normalization": (
                "Dikelola internal oleh Ultralytics."
            ),
            "resize": (
                "Letterbox dan resize dikelola internal "
                "oleh Ultralytics saat inferensi."
            ),
            "operations": [
                "RGB source image (preview only)",
            ],
            "note": (
                "Preview menggunakan gambar RGB sumber. "
                "Resize, letterbox, dan normalisasi YOLO "
                "tetap dikelola oleh Ultralytics."
            ),
        }

    # --------------------------------------------------------
    # RESEARCH PROFILE
    # --------------------------------------------------------

    _validate_research_parameters(
        normalization=normalization,
        contrast=contrast,
        denoise=denoise,
        resize_width=resize_width,
        resize_height=resize_height,
        denoise_kernel_size=denoise_kernel_size,
    )

    cv2 = _get_cv2()

    image = np.clip(
        rgb_image,
        0,
        255,
    ).astype(np.uint8)

    operations: list[str] = [
        "load RGB",
    ]

    # --------------------------------------------------------
    # GRAYSCALE
    # --------------------------------------------------------

    if grayscale:

        gray = cv2.cvtColor(
            image,
            cv2.COLOR_RGB2GRAY,
        )

        image = cv2.cvtColor(
            gray,
            cv2.COLOR_GRAY2RGB,
        )

        operations.append(
            "grayscale"
        )

    # --------------------------------------------------------
    # NORMALIZATION
    # --------------------------------------------------------

    if normalization != "none":

        image = _normalize_image(
            image,
            normalization,
        )

        operations.append(
            f"normalization:{normalization}"
        )

    # --------------------------------------------------------
    # CLAHE CONTRAST
    # --------------------------------------------------------

    if contrast == "clahe":

        clahe = cv2.createCLAHE(
            clipLimit=2.0,
            tileGridSize=(8, 8),
        )

        if grayscale:

            gray = cv2.cvtColor(
                image,
                cv2.COLOR_RGB2GRAY,
            )

            enhanced = clahe.apply(gray)

            image = cv2.cvtColor(
                enhanced,
                cv2.COLOR_GRAY2RGB,
            )

        else:

            lab = cv2.cvtColor(
                image,
                cv2.COLOR_RGB2LAB,
            )

            lightness, channel_a, channel_b = cv2.split(
                lab
            )

            enhanced_lightness = clahe.apply(
                lightness
            )

            image = cv2.cvtColor(
                cv2.merge(
                    (
                        enhanced_lightness,
                        channel_a,
                        channel_b,
                    )
                ),
                cv2.COLOR_LAB2RGB,
            )

        operations.append(
            "contrast:clahe"
        )

    # --------------------------------------------------------
    # DENOISING
    # --------------------------------------------------------

    if denoise == "gaussian":

        image = cv2.GaussianBlur(
            image,
            (
                denoise_kernel_size,
                denoise_kernel_size,
            ),
            0,
        )

        operations.append(
            f"denoise:gaussian:{denoise_kernel_size}"
        )

    elif denoise == "median":

        image = cv2.medianBlur(
            image,
            denoise_kernel_size,
        )

        operations.append(
            f"denoise:median:{denoise_kernel_size}"
        )

    # --------------------------------------------------------
    # RESIZE
    # --------------------------------------------------------

    if (
        resize_width is not None
        and resize_height is not None
    ):

        interpolation = (
            cv2.INTER_AREA
            if (
                resize_width < original_width
                or resize_height < original_height
            )
            else cv2.INTER_CUBIC
        )

        image = cv2.resize(
            image,
            (
                resize_width,
                resize_height,
            ),
            interpolation=interpolation,
        )

        operations.append(
            f"resize:{resize_width}x{resize_height}"
        )

    # --------------------------------------------------------
    # FINAL IMAGE
    # --------------------------------------------------------

    image = np.ascontiguousarray(
        np.clip(
            image,
            0,
            255,
        ).astype(np.uint8)
    )

    processed_height, processed_width = image.shape[:2]

    return image, {
        "profile": profile,
        "original_width": original_width,
        "original_height": original_height,
        "processed_width": processed_width,
        "processed_height": processed_height,
        "channels": 3,
        "dtype": "uint8",
        "normalization": normalization,
        "contrast": contrast,
        "denoise": denoise,
        "grayscale": grayscale,
        "denoise_kernel_size": denoise_kernel_size,
        "operations": operations,
        "note": (
            "Hasil merupakan preview preprocessing penelitian "
            "non-destruktif. MRI sumber dan input inferensi "
            "model tidak diubah."
        ),
    }


# ============================================================
# IMAGE PNG ENCODING
# ============================================================

def encode_image_png(
    image_array: np.ndarray,
) -> str:
    """
    Encode an RGB image into PNG Base64.
    """

    _validate_rgb_image(image_array)

    image_array = np.clip(
        image_array,
        0,
        255,
    ).astype(np.uint8)

    buffer = BytesIO()

    Image.fromarray(
        image_array
    ).save(
        buffer,
        format="PNG",
        optimize=True,
    )

    return base64.b64encode(
        buffer.getvalue()
    ).decode("ascii")


# ============================================================
# LABEL MASK RESIZE
# ============================================================

def resize_label_mask(
    mask: np.ndarray,
    width: int,
    height: int,
) -> np.ndarray:
    """
    Resize a semantic segmentation mask using nearest-neighbor.

    Nearest-neighbor preserves class IDs.

    Example:
        0 = Background
        1 = Glioma
        2 = Meningioma
        3 = Pituitary
    """

    _validate_mask(mask)

    if width < 1 or height < 1:
        raise ValueError(
            "Dimensi tujuan mask tidak valid."
        )

    image = Image.fromarray(
        mask.astype(np.uint8)
    )

    image = image.resize(
        (width, height),
        Image.Resampling.NEAREST,
    )

    return np.asarray(
        image,
        dtype=np.uint8,
    ).copy()


# ============================================================
# MASK PNG ENCODING
# ============================================================

def encode_mask_png(
    mask: np.ndarray,
) -> str:
    """
    Encode a semantic mask into PNG Base64.
    """

    _validate_mask(mask)

    buffer = BytesIO()

    Image.fromarray(
        mask.astype(np.uint8)
    ).save(
        buffer,
        format="PNG",
        optimize=True,
    )

    return base64.b64encode(
        buffer.getvalue()
    ).decode("ascii")


# ============================================================
# MASK PNG DECODING
# ============================================================

def decode_mask_png(
    encoded: str,
) -> np.ndarray:
    """
    Decode PNG Base64 into a 2D uint8 semantic mask.

    Supports:
        Raw Base64
        data:image/png;base64,...
    """

    if not isinstance(encoded, str) or not encoded.strip():
        raise ValueError(
            "Data mask kosong."
        )

    encoded = encoded.strip()

    # --------------------------------------------------------
    # DATA URI
    # --------------------------------------------------------

    if encoded.startswith("data:"):

        try:
            header, encoded = encoded.split(
                ",",
                1,
            )

        except ValueError as error:
            raise ValueError(
                "Format data URI mask tidak valid."
            ) from error

        if (
            not header.lower().startswith("data:image/png;")
            or ";base64" not in header.lower()
        ):
            raise ValueError(
                "Mask data URI harus berupa PNG Base64."
            )

    # --------------------------------------------------------
    # BASE64 DECODING
    # --------------------------------------------------------

    try:
        raw = base64.b64decode(
            encoded,
            validate=True,
        )

    except (
        ValueError,
        binascii.Error,
    ) as error:
        raise ValueError(
            "Mask Base64 tidak valid."
        ) from error

    if not raw:
        raise ValueError(
            "Data mask hasil decoding kosong."
        )

    # --------------------------------------------------------
    # PNG DECODING
    # --------------------------------------------------------

    try:
        with Image.open(BytesIO(raw)) as image:

            if image.format != "PNG":
                raise ValueError(
                    "Mask harus berformat PNG."
                )

            width, height = image.size

            if (
                width < 1
                or height < 1
                or width * height > MAX_IMAGE_PIXELS
            ):
                raise ValueError(
                    "Dimensi mask tidak valid atau terlalu besar."
                )

            image.load()

            mask = np.asarray(
                image.convert("L"),
                dtype=np.uint8,
            ).copy()

    except ValueError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
    ) as error:
        raise ValueError(
            "File mask PNG tidak dapat dibaca."
        ) from error

    if mask.ndim != 2:
        raise ValueError(
            "Hasil decoding harus berupa mask 2D."
        )

    return mask
