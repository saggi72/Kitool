"""OpenCV engine package (M25 addendum).

A classical OpenCV processing layer for PCB images: preprocessing, board
and component detection, registration, layout analysis, anomaly detection
and reference comparison.

The engine observes visual layout quality. KiCad geometry stays
authoritative: a detection never overrides the PCB data, and a
low-confidence result is NOT_VERIFIED.
"""
from .anomaly import (
    AnomalyResult,
    ComparisonResult,
    VisualAnomaly,
    compare_layouts,
    detect_anomalies,
)
from .detection import (
    BoardDetection,
    ContourRegion,
    RegionDetection,
    detect_board_boundary,
    detect_component_regions,
    draw_detections,
)
from .layout_analysis import (
    DensityResult,
    GroupMetrics,
    density_heatmap,
    group_metrics,
    inter_group_distance,
    nearest_neighbor_distances,
)
from .preprocessing import (
    CONTRAST_CLAHE,
    CONTRAST_GAMMA,
    CONTRAST_HISTOGRAM,
    CONTRAST_NONE,
    DENOISE_BILATERAL,
    DENOISE_GAUSSIAN,
    DENOISE_MEDIAN,
    DENOISE_NONE,
    THRESH_ADAPTIVE,
    THRESH_GLOBAL,
    THRESH_OTSU,
    OpenCVError,
    PreprocessConfig,
    PreprocessResult,
    denoise,
    enhance_contrast,
    load_cv_image,
    preprocess,
    threshold,
    to_gray,
    to_hsv,
    to_lab,
)
from .registration import (
    MIN_HOMOGRAPHY_ANCHORS,
    OpenCVRegistration,
    apply_transform,
    register_board_box,
    register_homography,
    warp_to_pcb,
)

__all__ = [
    "AnomalyResult",
    "BoardDetection",
    "CONTRAST_CLAHE",
    "CONTRAST_GAMMA",
    "CONTRAST_HISTOGRAM",
    "CONTRAST_NONE",
    "ComparisonResult",
    "ContourRegion",
    "DENOISE_BILATERAL",
    "DENOISE_GAUSSIAN",
    "DENOISE_MEDIAN",
    "DENOISE_NONE",
    "DensityResult",
    "GroupMetrics",
    "MIN_HOMOGRAPHY_ANCHORS",
    "OpenCVError",
    "OpenCVRegistration",
    "PreprocessConfig",
    "PreprocessResult",
    "RegionDetection",
    "THRESH_ADAPTIVE",
    "THRESH_GLOBAL",
    "THRESH_OTSU",
    "VisualAnomaly",
    "apply_transform",
    "compare_layouts",
    "denoise",
    "density_heatmap",
    "detect_anomalies",
    "detect_board_boundary",
    "detect_component_regions",
    "draw_detections",
    "enhance_contrast",
    "group_metrics",
    "inter_group_distance",
    "load_cv_image",
    "nearest_neighbor_distances",
    "preprocess",
    "register_board_box",
    "register_homography",
    "threshold",
    "to_gray",
    "to_hsv",
    "to_lab",
    "warp_to_pcb",
]
