"""Vision package (M24).

Vision-guided PCB inspection: image loading, feature detection,
image-to-PCB registration, component matching, functional region analysis,
visual inspection and reference comparison.

The package uses PyQt6's QImage for image loading (PNG, JPG, BMP, TIFF,
WebP, SVG) and NumPy for pixel processing. OpenCV is not required: the
feature detection works on NumPy arrays with thresholding and connected
component labelling.
"""
from .image_io import (
    ImageError,
    ImageMetadata,
    ImageProcessingConfig,
    ImageProcessingResult,
    load_image,
    normalize_image,
)
from .models import (
    BoardBoundary,
    ComponentDetection,
    ComponentMatch,
    CoordinateTransform,
    FunctionalRegion,
    PCBFeature,
    RegistrationResult,
    VisualInspectionFinding,
)

__all__ = [
    "BoardBoundary",
    "ComponentDetection",
    "ComponentMatch",
    "CoordinateTransform",
    "FunctionalRegion",
    "ImageError",
    "ImageMetadata",
    "ImageProcessingConfig",
    "ImageProcessingResult",
    "PCBFeature",
    "RegistrationResult",
    "VisualInspectionFinding",
    "load_image",
    "normalize_image",
]
