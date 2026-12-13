
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class MRI2DPreprocessingRequest(BaseModel):
    """
    Request schema for 2D MRI preprocessing.

    Profiles:
    - research: custom preprocessing operations are allowed.
    - attention_unet: preserve Attention U-Net input pipeline.
    - yolo11_seg: preserve YOLO11-Seg input pipeline.
    """

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )

    # --------------------------------------------------------
    # PREPROCESSING PROFILE
    # --------------------------------------------------------

    profile: Literal[
        "research",
        "attention_unet",
        "yolo11_seg",
    ] = "research"

    # --------------------------------------------------------
    # NORMALIZATION
    # --------------------------------------------------------

    normalization: Literal[
        "none",
        "minmax",
        "zscore",
        "percentile",
    ] = "none"

    # --------------------------------------------------------
    # CONTRAST ENHANCEMENT
    # --------------------------------------------------------

    contrast: Literal[
        "none",
        "clahe",
    ] = "none"

    # --------------------------------------------------------
    # DENOISING
    # --------------------------------------------------------

    denoise: Literal[
        "none",
        "gaussian",
        "median",
    ] = "none"

    denoise_kernel_size: int = Field(
        default=5,
        ge=3,
        le=31,
        description=(
            "Odd kernel size used for Gaussian or median denoising."
        ),
    )

    # --------------------------------------------------------
    # IMAGE COLOR
    # --------------------------------------------------------

    grayscale: bool = False

    # --------------------------------------------------------
    # IMAGE RESIZING
    # --------------------------------------------------------

    resize_width: int | None = Field(
        default=None,
        ge=32,
        le=2048,
        description="Custom output image width.",
    )

    resize_height: int | None = Field(
        default=None,
        ge=32,
        le=2048,
        description="Custom output image height.",
    )

    # --------------------------------------------------------
    # VALIDATION
    # --------------------------------------------------------

    @model_validator(mode="after")
    def validate_resize_pair(self):
        """
        Width and height must either both be provided
        or both be omitted.
        """

        if (
            self.resize_width is None
        ) != (
            self.resize_height is None
        ):
            raise ValueError(
                "resize_width dan resize_height harus diisi bersamaan."
            )

        return self

    @model_validator(mode="after")
    def validate_denoise_kernel(self):
        """
        OpenCV Gaussian and median filters require
        an odd kernel size.
        """

        if self.denoise_kernel_size % 2 == 0:
            raise ValueError(
                "denoise_kernel_size harus berupa angka ganjil."
            )

        return self

    @model_validator(mode="after")
    def validate_model_profile(self):
        """
        Model-specific profiles must preserve their
        respective model preprocessing pipelines.

        Custom transformations are only allowed
        under the research profile.
        """

        if self.profile != "research":
            has_custom_transformations = any(
                (
                    self.normalization != "none",
                    self.contrast != "none",
                    self.denoise != "none",
                    self.grayscale,
                    self.resize_width is not None,
                    self.resize_height is not None,
                )
            )

            if has_custom_transformations:
                raise ValueError(
                    "Transformasi kustom hanya tersedia pada "
                    "profile research. Pipeline model harus "
                    "mengikuti preprocessing masing-masing."
                )

        return self
