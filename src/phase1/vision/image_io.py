"""Image loading and normalization (M24.1).

Loads PNG, JPG, BMP, TIFF, WebP and SVG through PyQt6's QImage, converts to
a NumPy array and records the metadata. The original file is never
modified: normalization works on a copy.

QImage is used instead of OpenCV because it ships with PyQt6, which the
project already depends on, and it reads every format a PCB render or a
board photograph uses.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PyQt6.QtGui import QImage, QImageReader

from .models import (
    KIND_PHOTOGRAPH,
    KIND_RENDER,
    KIND_SCREENSHOT,
    KIND_UNKNOWN,
    NOT_VERIFIED,
    ImageMetadata,
)

# Formats QImage reads. SVG is rasterized by QImageReader.
SUPPORTED_FORMATS = {
    "png", "jpg", "jpeg", "jfif", "bmp", "tif", "tiff", "webp", "svg", "svgz",
    "gif", "pbm", "pgm", "ppm", "xbm", "xpm", "tga", "ico", "cur", "icns",
}

# File extensions that suggest a photograph rather than a render.
_PHOTO_EXTENSIONS = {"jpg", "jpeg", "jfif"}


class ImageError(ValueError):
    pass


@dataclass
class ImageProcessingConfig:
    """Normalization parameters. Every step is optional."""

    to_grayscale: bool = False
    resize_max_px: int | None = None
    threshold: int | None = None
    invert: bool = False

    def to_dict(self) -> dict:
        return {
            "to_grayscale": self.to_grayscale,
            "resize_max_px": self.resize_max_px,
            "threshold": self.threshold,
            "invert": self.invert,
        }


@dataclass
class ImageProcessingResult:
    """Result of loading and normalizing one image."""

    status: str = NOT_VERIFIED
    metadata: ImageMetadata | None = None
    array: np.ndarray | None = None
    steps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "metadata": self.metadata.to_dict() if self.metadata else None,
            "shape": list(self.array.shape) if self.array is not None else None,
            "steps": list(self.steps),
            "warnings": list(self.warnings),
            "error": self.error,
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def guess_image_kind(path: Path) -> str:
    """Guess the image kind from the file name and extension.

    A KiCad render is usually a PNG named after the board; a photograph is
    usually a JPEG. The guess is a hint: the caller can override it.
    """
    suffix = path.suffix.lower().lstrip(".")
    if suffix in _PHOTO_EXTENSIONS:
        return KIND_PHOTOGRAPH
    if suffix == "png":
        name = path.stem.lower()
        if any(hint in name for hint in ("render", "top", "bottom", "board")):
            return KIND_RENDER
        if "screenshot" in name:
            return KIND_SCREENSHOT
    return KIND_UNKNOWN


def _qimage_to_array(image: QImage) -> np.ndarray:
    """Convert a QImage to a NumPy array (height, width, channels).

    QImage pads every row to a 4-byte boundary, so the buffer is reshaped
    with ``bytesPerLine`` first and then cropped to the real width.
    """
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width = image.width()
    height = image.height()
    bytes_per_line = image.bytesPerLine()
    buffer = image.constBits()
    buffer.setsize(bytes_per_line * height)
    raw = np.frombuffer(buffer, dtype=np.uint8).reshape(
        (height, bytes_per_line)
    )
    # RGBA8888 is 4 bytes per pixel; crop the row padding.
    array = raw[:, : width * 4].reshape((height, width, 4))
    return array.copy()


def load_image(
    path: Path,
    config: ImageProcessingConfig | None = None,
    image_kind: str | None = None,
) -> ImageProcessingResult:
    """Load one image and optionally normalize it.

    Raises ImageError for a missing, unreadable or unsupported file. The
    original file is never modified.
    """
    config = config or ImageProcessingConfig()
    path = Path(path)
    if not path.is_file():
        raise ImageError(f"Image does not exist: {path}")

    suffix = path.suffix.lower().lstrip(".")
    if suffix not in SUPPORTED_FORMATS:
        raise ImageError(
            f"Unsupported image format '{suffix}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_FORMATS))}."
        )

    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ImageError(
            f"Cannot read image {path.name}: {reader.errorString()}"
        )

    array = _qimage_to_array(image)
    metadata = ImageMetadata(
        path=str(path.resolve()),
        image_kind=image_kind or guess_image_kind(path),
        format=suffix,
        width=image.width(),
        height=image.height(),
        channels=array.shape[2],
        color_space="RGBA",
        sha256=_sha256(path),
        status="LOADED",
    )
    result = ImageProcessingResult(
        status="COMPLETED",
        metadata=metadata,
        array=array,
    )

    if config.to_grayscale:
        result.array = _to_grayscale(result.array)
        result.steps.append("grayscale")
        metadata.color_space = "GRAY"
        metadata.channels = 1

    if config.resize_max_px is not None:
        result.array = _resize(result.array, config.resize_max_px)
        result.steps.append(f"resize_max_{config.resize_max_px}")
        metadata.height, metadata.width = result.array.shape[:2]

    if config.threshold is not None:
        result.array = _threshold(result.array, config.threshold)
        result.steps.append(f"threshold_{config.threshold}")

    if config.invert:
        result.array = 255 - result.array
        result.steps.append("invert")

    metadata.preprocessing = list(result.steps)
    return result


def normalize_image(
    result: ImageProcessingResult,
    config: ImageProcessingConfig,
) -> ImageProcessingResult:
    """Apply normalization to an already loaded result.

    The original array is not modified: a new result is returned.
    """
    if result.array is None:
        raise ImageError("Cannot normalize an image that was not loaded.")
    array = result.array.copy()
    steps = list(result.steps)
    metadata = result.metadata

    if config.to_grayscale and array.ndim == 3:
        array = _to_grayscale(array)
        steps.append("grayscale")
        if metadata:
            metadata.color_space = "GRAY"
            metadata.channels = 1

    if config.resize_max_px is not None:
        array = _resize(array, config.resize_max_px)
        steps.append(f"resize_max_{config.resize_max_px}")
        if metadata:
            metadata.height, metadata.width = array.shape[:2]

    if config.threshold is not None:
        array = _threshold(array, config.threshold)
        steps.append(f"threshold_{config.threshold}")

    if config.invert:
        array = 255 - array
        steps.append("invert")

    if metadata:
        metadata.preprocessing = steps
    return ImageProcessingResult(
        status="COMPLETED",
        metadata=metadata,
        array=array,
        steps=steps,
        warnings=list(result.warnings),
    )


def _to_grayscale(array: np.ndarray) -> np.ndarray:
    """Luminance grayscale from an RGBA array."""
    if array.ndim == 2:
        return array
    rgb = array[:, :, :3].astype(np.float32)
    gray = (
        0.299 * rgb[:, :, 0]
        + 0.587 * rgb[:, :, 1]
        + 0.114 * rgb[:, :, 2]
    )
    return gray.astype(np.uint8)


def _resize(array: np.ndarray, max_px: int) -> np.ndarray:
    """Downscale so the longest side is at most max_px.

    Nearest-neighbour sampling keeps the operation deterministic and cheap;
    the inspection works on structure, not on fine detail.
    """
    if max_px <= 0:
        raise ImageError("resize_max_px must be positive.")
    height, width = array.shape[:2]
    longest = max(height, width)
    if longest <= max_px:
        return array
    factor = max_px / longest
    new_h = max(1, int(height * factor))
    new_w = max(1, int(width * factor))
    rows = (np.arange(new_h) / factor).astype(int).clip(0, height - 1)
    cols = (np.arange(new_w) / factor).astype(int).clip(0, width - 1)
    return array[rows][:, cols]


def _threshold(array: np.ndarray, value: int) -> np.ndarray:
    """Binary threshold: 255 above the value, 0 below."""
    if not 0 <= value <= 255:
        raise ImageError("threshold must be between 0 and 255.")
    if array.ndim == 3:
        gray = _to_grayscale(array)
    else:
        gray = array
    return np.where(gray >= value, 255, 0).astype(np.uint8)
