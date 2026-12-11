"""OpenCV preprocessing pipeline (M25 addendum).

Loads and normalizes PCB images for the OpenCV analysis stages. Every
stage is independent and returns its own result, so a caller can run only
the stages it needs.

The original image data is never modified: every function returns a new
array.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# Supported input formats.
SUPPORTED_FORMATS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

# Denoise methods.
DENOISE_NONE = "NONE"
DENOISE_GAUSSIAN = "GAUSSIAN"
DENOISE_MEDIAN = "MEDIAN"
DENOISE_BILATERAL = "BILATERAL"

# Contrast methods.
CONTRAST_NONE = "NONE"
CONTRAST_HISTOGRAM = "HISTOGRAM"
CONTRAST_CLAHE = "CLAHE"
CONTRAST_GAMMA = "GAMMA"

# Threshold methods.
THRESH_GLOBAL = "GLOBAL"
THRESH_ADAPTIVE = "ADAPTIVE"
THRESH_OTSU = "OTSU"


class OpenCVError(ValueError):
    """Raised when an image cannot be loaded or processed."""


@dataclass
class PreprocessConfig:
    """Preprocessing parameters."""

    denoise: str = DENOISE_MEDIAN
    denoise_kernel: int = 3
    contrast: str = CONTRAST_NONE
    contrast_clip: float = 2.0
    gamma: float = 1.0
    threshold: str = THRESH_OTSU
    adaptive_block: int = 31
    adaptive_c: int = 5
    max_dimension_px: int = 0  # 0 = keep the original size


@dataclass
class PreprocessResult:
    """Result of one preprocessing run."""

    original: np.ndarray | None = None
    gray: np.ndarray | None = None
    hsv: np.ndarray | None = None
    lab: np.ndarray | None = None
    denoised: np.ndarray | None = None
    enhanced: np.ndarray | None = None
    binary: np.ndarray | None = None
    stages: list[str] = field(default_factory=list)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "stages": list(self.stages),
            "shape": (
                list(self.original.shape) if self.original is not None else []
            ),
        }


def load_cv_image(path: Path) -> np.ndarray:
    """Load an image as a BGR array.

    Raises OpenCVError for a missing, unreadable or unsupported file.
    """
    path = Path(path)
    if not path.is_file():
        raise OpenCVError(f"Image does not exist: {path}")
    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise OpenCVError(
            f"Unsupported image format '{path.suffix}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_FORMATS))}."
        )
    # imdecode handles non-ASCII paths that imread cannot open on Windows.
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError as exc:
        raise OpenCVError(f"Cannot read image {path.name}: {exc}") from exc
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise OpenCVError(f"Cannot decode image {path.name}.")
    return image


def to_gray(image: np.ndarray) -> np.ndarray:
    """Convert a BGR or grayscale image to grayscale."""
    if image.ndim == 2:
        return image.copy()
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def to_hsv(image: np.ndarray) -> np.ndarray:
    """Convert a BGR image to HSV."""
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(image, cv2.COLOR_BGR2HSV)


def to_lab(image: np.ndarray) -> np.ndarray:
    """Convert a BGR image to LAB."""
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(image, cv2.COLOR_BGR2LAB)


def resize_max(image: np.ndarray, max_dimension_px: int) -> np.ndarray:
    """Downscale so the longest side is at most max_dimension_px."""
    if max_dimension_px <= 0:
        return image
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest <= max_dimension_px:
        return image
    scale = max_dimension_px / longest
    return cv2.resize(
        image, (int(width * scale), int(height * scale)),
        interpolation=cv2.INTER_AREA,
    )


def denoise(image: np.ndarray, method: str = DENOISE_MEDIAN,
            kernel: int = 3) -> np.ndarray:
    """Reduce noise without destroying pad boundaries."""
    kernel = max(1, kernel | 1)  # odd kernel
    if method == DENOISE_NONE:
        return image.copy()
    if method == DENOISE_GAUSSIAN:
        return cv2.GaussianBlur(image, (kernel, kernel), 0)
    if method == DENOISE_MEDIAN:
        return cv2.medianBlur(image, kernel)
    if method == DENOISE_BILATERAL:
        return cv2.bilateralFilter(image, kernel, 75, 75)
    raise OpenCVError(f"Unknown denoise method: {method}")


def enhance_contrast(image: np.ndarray, method: str = CONTRAST_NONE,
                     clip: float = 2.0, gamma: float = 1.0) -> np.ndarray:
    """Increase contrast for low-contrast renders and photographs."""
    if method == CONTRAST_NONE:
        return image.copy()
    gray = to_gray(image)
    if method == CONTRAST_HISTOGRAM:
        equalized = cv2.equalizeHist(gray)
    elif method == CONTRAST_CLAHE:
        clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8))
        equalized = clahe.apply(gray)
    elif method == CONTRAST_GAMMA:
        table = np.array([
            ((i / 255.0) ** gamma) * 255 for i in range(256)
        ]).astype(np.uint8)
        equalized = cv2.LUT(gray, table)
    else:
        raise OpenCVError(f"Unknown contrast method: {method}")
    return equalized


def threshold(image: np.ndarray, method: str = THRESH_OTSU,
              block: int = 31, c: int = 5) -> np.ndarray:
    """Binarize a grayscale image."""
    gray = to_gray(image)
    if method == THRESH_GLOBAL:
        _, binary = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY)
    elif method == THRESH_ADAPTIVE:
        block = max(3, block | 1)  # odd block
        binary = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, block, c,
        )
    elif method == THRESH_OTSU:
        _, binary = cv2.threshold(
            gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )
    else:
        raise OpenCVError(f"Unknown threshold method: {method}")
    return binary


def preprocess(image: np.ndarray,
               config: PreprocessConfig | None = None) -> PreprocessResult:
    """Run the full preprocessing chain and keep every intermediate stage."""
    config = config or PreprocessConfig()
    result = PreprocessResult()
    result.original = resize_max(image, config.max_dimension_px)
    result.stages.append("load")

    result.gray = to_gray(result.original)
    result.stages.append("gray")
    result.hsv = to_hsv(result.original)
    result.lab = to_lab(result.original)
    result.stages.append("color")

    result.denoised = denoise(
        result.original, config.denoise, config.denoise_kernel
    )
    result.stages.append(f"denoise:{config.denoise}")

    result.enhanced = enhance_contrast(
        result.denoised, config.contrast, config.contrast_clip, config.gamma
    )
    result.stages.append(f"contrast:{config.contrast}")

    result.binary = threshold(
        result.enhanced, config.threshold,
        config.adaptive_block, config.adaptive_c,
    )
    result.stages.append(f"threshold:{config.threshold}")
    return result
