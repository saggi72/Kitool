# M24 Image Processing — Phase 1

**Ngày:** 2026-12-09  
**Trạng thái:** Phase 1 hoàn thành

---

## 1. Tổng quan

Phase 1 xây dựng nền tảng image processing cho M24: load ảnh, extract metadata, normalize.

**Công nghệ:** PyQt6 QImage + NumPy (không cần OpenCV).

---

## 2. Tại sao không dùng OpenCV?

OpenCV wheels bị chặn (403 MediaTypeBlocked) từ mọi nguồn:
- `files.pythonhosted.org` — 403
- `pypi.tuna.tsinghua.edu.cn` — 403
- `mirrors.aliyun.com` — timeout

**Giải pháp:** PyQt6 QImage đã có sẵn và hỗ trợ đủ formats:

| Format | Hỗ trợ |
|---|---|
| PNG | ✅ |
| JPG/JPEG | ✅ |
| BMP | ✅ |
| TIFF | ✅ |
| WebP | ✅ |
| SVG | ✅ (rasterized) |

NumPy xử lý pixel array. Feature detection (Phase 2) sẽ dùng thresholding + connected component labelling trên NumPy array.

---

## 3. Module structure

```
src/phase1/vision/
├── __init__.py       # Package exports
├── models.py         # Data models (ImageMetadata, PCBFeature, ...)
└── image_io.py       # Load, metadata, normalize
```

---

## 4. Image loading

### 4.1 API

```python
from phase1.vision.image_io import load_image, ImageProcessingConfig

# Load only
result = load_image(Path("board.png"))
# result.status = "COMPLETED"
# result.metadata.width, .height, .format, .sha256
# result.array = NumPy (height, width, 4) RGBA

# Load + normalize
result = load_image(
    Path("board.png"),
    ImageProcessingConfig(
        to_grayscale=True,
        resize_max_px=400,
        threshold=128,
        invert=False,
    ),
)
```

### 4.2 Metadata

| Field | Nội dung |
|---|---|
| `path` | Absolute path |
| `image_kind` | RENDER, PHOTOGRAPH, SCREENSHOT, ASSEMBLY, UNKNOWN |
| `format` | png, jpg, bmp, ... |
| `width`, `height` | Pixels |
| `channels` | 4 (RGBA) hoặc 1 (GRAY) |
| `color_space` | RGBA, GRAY |
| `sha256` | File hash |
| `preprocessing` | List of steps applied |
| `status` | LOADED, NOT_VERIFIED |

### 4.3 Image kind detection

```python
guess_image_kind(Path("board_render.png"))  # → RENDER
guess_image_kind(Path("board.jpg"))         # → PHOTOGRAPH
guess_image_kind(Path("image.png"))         # → UNKNOWN
```

**Lưu ý:** Đây là hint, caller có thể override qua `image_kind` parameter.

---

## 5. Normalization

| Step | Config | Kết quả |
|---|---|---|
| Grayscale | `to_grayscale=True` | Luminance (0.299R + 0.587G + 0.114B) |
| Resize | `resize_max_px=N` | Downscale longest side to N (nearest-neighbour) |
| Threshold | `threshold=N` | Binary: 255 if ≥ N, else 0 |
| Invert | `invert=True` | 255 - pixel |

**Nguyên tắc:**
- Không modify original file
- Không modify original array (normalize_image trả copy)
- Deterministic (cùng input → cùng output)

---

## 6. Error handling

| Lỗi | Exception |
|---|---|
| File không tồn tại | `ImageError("does not exist")` |
| Format không hỗ trợ | `ImageError("Unsupported")` |
| File hỏng | `ImageError("Cannot read")` |
| resize_max_px ≤ 0 | `ImageError("positive")` |
| threshold ngoài 0-255 | `ImageError("between 0 and 255")` |

---

## 7. Tests — 27 tests

| Nhóm | Số test |
|---|---|
| Loading | 7 |
| Metadata | 4 |
| Image kind | 4 |
| Normalization | 9 |
| Reproducibility | 2 |
| Error handling | 1 |

**Kết quả:** 27 passed

---

## 8. Kỹ thuật quan trọng

### 8.1 QImage row padding

QImage pad mỗi row lên 4-byte boundary. Khi convert sang NumPy:

```python
bytes_per_line = image.bytesPerLine()
raw = np.frombuffer(buffer, dtype=np.uint8).reshape((height, bytes_per_line))
array = raw[:, : width * 4].reshape((height, width, 4))
```

**Không crop padding → pixel sai** (bug đã fix trong Phase 1).

### 8.2 RGBA8888 format

QImage convert sang `Format_RGBA8888` trước khi đọc buffer:
- Byte order: R, G, B, A
- 4 bytes per pixel
- Không phụ thuộc endianness

---

## 9. Hạn chế

| Hạn chế | Ghi chú |
|---|---|
| Không có OpenCV | Feature detection dùng NumPy thuần |
| Resize nearest-neighbour | Không có bilinear/bicubic |
| Không có perspective correction | Phase 3 (registration) |
| Không có noise reduction | Có thể thêm sau |
| SVG rasterization | Phụ thuộc Qt SVG plugin |

---

## 10. Tiếp theo — Phase 2

Phase 2 sẽ xây dựng PCB feature detection:
- Board boundary detection (contour từ thresholded image)
- Component region detection (connected components)
- Annotated image generation

Dùng NumPy array từ Phase 1, không cần OpenCV.
