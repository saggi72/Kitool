"""M24 Phase 1 tests: image loading and normalization.

Covers the supported formats, the metadata, the normalization steps, the
error handling and the reproducibility. Uses the PNG renders committed in
output/renders and synthetic images written to a temp directory.
"""
import sys
from pathlib import Path

import numpy as np
import pytest
from PyQt6.QtGui import QColor, QImage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.image_io import (  # noqa: E402
    ImageError,
    ImageProcessingConfig,
    guess_image_kind,
    load_image,
    normalize_image,
)
from phase1.vision.models import (  # noqa: E402
    KIND_PHOTOGRAPH,
    KIND_RENDER,
    KIND_UNKNOWN,
)

RENDER_PNG = ROOT / "output" / "renders" / "power_module-matched.png"


def _write_png(path: Path, width: int = 40, height: int = 30,
               color=(200, 100, 50)) -> Path:
    """Write a solid-colour PNG through QImage."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(*color))
    assert image.save(str(path), "PNG")
    return path


def _write_jpg(path: Path, width: int = 40, height: int = 30) -> Path:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(120, 120, 120))
    assert image.save(str(path), "JPG")
    return path


def _write_bmp(path: Path, width: int = 40, height: int = 30) -> Path:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(10, 200, 10))
    assert image.save(str(path), "BMP")
    return path


# --- loading --------------------------------------------------------------

def test_load_real_render():
    result = load_image(RENDER_PNG)
    assert result.status == "COMPLETED"
    assert result.metadata.width > 0
    assert result.metadata.height > 0
    assert result.array is not None
    assert result.array.shape[2] == 4


def test_load_png(tmp_path):
    path = _write_png(tmp_path / "board.png")
    result = load_image(path)
    assert result.metadata.format == "png"
    assert result.metadata.width == 40
    assert result.metadata.height == 30


def test_load_jpg(tmp_path):
    path = _write_jpg(tmp_path / "photo.jpg")
    result = load_image(path)
    assert result.metadata.format == "jpg"
    assert result.metadata.image_kind == KIND_PHOTOGRAPH


def test_load_bmp(tmp_path):
    path = _write_bmp(tmp_path / "board.bmp")
    result = load_image(path)
    assert result.metadata.format == "bmp"


def test_load_missing_file(tmp_path):
    with pytest.raises(ImageError, match="does not exist"):
        load_image(tmp_path / "missing.png")


def test_load_unsupported_format(tmp_path):
    path = tmp_path / "file.xyz"
    path.write_text("not an image", encoding="utf-8")
    with pytest.raises(ImageError, match="Unsupported"):
        load_image(path)


def test_load_corrupted_file(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not a real png")
    with pytest.raises(ImageError, match="Cannot read"):
        load_image(path)


# --- metadata -------------------------------------------------------------

def test_metadata_sha256(tmp_path):
    path = _write_png(tmp_path / "board.png")
    result = load_image(path)
    assert len(result.metadata.sha256) == 64


def test_metadata_sha256_is_stable(tmp_path):
    path = _write_png(tmp_path / "board.png")
    first = load_image(path).metadata.sha256
    second = load_image(path).metadata.sha256
    assert first == second


def test_metadata_path_is_absolute(tmp_path):
    path = _write_png(tmp_path / "board.png")
    result = load_image(path)
    assert Path(result.metadata.path).is_absolute()


def test_metadata_to_dict(tmp_path):
    path = _write_png(tmp_path / "board.png")
    data = load_image(path).metadata.to_dict()
    assert data["format"] == "png"
    assert data["width"] == 40


# --- image kind -----------------------------------------------------------

def test_guess_kind_render():
    assert guess_image_kind(Path("board_render.png")) == KIND_RENDER
    assert guess_image_kind(Path("top.png")) == KIND_RENDER


def test_guess_kind_photograph():
    assert guess_image_kind(Path("board.jpg")) == KIND_PHOTOGRAPH


def test_guess_kind_unknown():
    assert guess_image_kind(Path("image.png")) == KIND_UNKNOWN


def test_kind_override(tmp_path):
    path = _write_png(tmp_path / "board.png")
    result = load_image(path, image_kind=KIND_PHOTOGRAPH)
    assert result.metadata.image_kind == KIND_PHOTOGRAPH


# --- normalization --------------------------------------------------------

def test_grayscale(tmp_path):
    path = _write_png(tmp_path / "board.png")
    result = load_image(path, ImageProcessingConfig(to_grayscale=True))
    assert result.array.ndim == 2
    assert "grayscale" in result.steps
    assert result.metadata.color_space == "GRAY"


def test_resize(tmp_path):
    path = _write_png(tmp_path / "board.png", width=200, height=100)
    result = load_image(path, ImageProcessingConfig(resize_max_px=50))
    assert max(result.array.shape[:2]) == 50
    assert "resize_max_50" in result.steps


def test_resize_keeps_small_image(tmp_path):
    path = _write_png(tmp_path / "board.png", width=20, height=10)
    result = load_image(path, ImageProcessingConfig(resize_max_px=100))
    assert result.array.shape[:2] == (10, 20)


def test_threshold(tmp_path):
    path = _write_png(tmp_path / "board.png", color=(200, 200, 200))
    result = load_image(path, ImageProcessingConfig(threshold=128))
    # A light grey image is above the threshold: every pixel becomes 255.
    assert result.array.min() == 255


def test_threshold_below(tmp_path):
    path = _write_png(tmp_path / "board.png", color=(10, 10, 10))
    result = load_image(path, ImageProcessingConfig(threshold=128))
    assert result.array.max() == 0


def test_invert(tmp_path):
    path = _write_png(tmp_path / "board.png", color=(200, 200, 200))
    result = load_image(path, ImageProcessingConfig(invert=True))
    assert "invert" in result.steps


def test_normalize_does_not_modify_original(tmp_path):
    path = _write_png(tmp_path / "board.png")
    original = load_image(path)
    before = original.array.copy()
    normalize_image(original, ImageProcessingConfig(to_grayscale=True))
    assert np.array_equal(original.array, before)


def test_normalize_requires_loaded_image():
    from phase1.vision.image_io import ImageProcessingResult

    with pytest.raises(ImageError, match="not loaded"):
        normalize_image(ImageProcessingResult(), ImageProcessingConfig())


def test_resize_rejects_bad_value(tmp_path):
    path = _write_png(tmp_path / "board.png")
    with pytest.raises(ImageError, match="positive"):
        load_image(path, ImageProcessingConfig(resize_max_px=0))


def test_threshold_rejects_bad_value(tmp_path):
    path = _write_png(tmp_path / "board.png")
    with pytest.raises(ImageError, match="between 0 and 255"):
        load_image(path, ImageProcessingConfig(threshold=300))


# --- reproducibility ------------------------------------------------------

def test_reproducible_processing(tmp_path):
    path = _write_png(tmp_path / "board.png", width=100, height=80)
    config = ImageProcessingConfig(
        to_grayscale=True, resize_max_px=40, threshold=100
    )
    first = load_image(path, config)
    second = load_image(path, config)
    assert np.array_equal(first.array, second.array)
    assert first.steps == second.steps


def test_result_to_dict(tmp_path):
    path = _write_png(tmp_path / "board.png")
    data = load_image(path).to_dict()
    assert data["status"] == "COMPLETED"
    assert data["metadata"]["format"] == "png"
    assert data["shape"]
