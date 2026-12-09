# M22.3 — Datasheet Current Intelligence

**Ngày:** 2026-12-09  
**Trạng thái:** Hoàn thành

---

## 1. Mục tiêu

Trích xuất thông tin dòng điện từ datasheet và quản lý như evidence, hỗ trợ
M22.2. Module đọc và lưu evidence, không tự suy đoán thông số điện.

---

## 2. Phân biệt các loại current

| Type | Ý nghĩa | Dùng làm design current? |
|---|---|---|
| `absolute_maximum` | Rating phá hủy linh kiện | **Không bao giờ** |
| `recommended` | Dải hoạt động từ datasheet | Có (nếu confirmed) |
| `peak` | Rating xung ngắn | **Không** |
| `continuous` | Rating steady-state | Có (nếu confirmed) |
| `supply` | Dòng linh kiện tự tiêu thụ | **Không** |
| `output` | Dòng linh kiện cấp ra | **Không** (trừ khi user xác nhận là design) |

**Nguyên tắc:** Chỉ `continuous` hoặc `recommended` + confirmed + confidence HIGH/MEDIUM mới usable.

---

## 3. Confidence model

| Level | Ý nghĩa |
|---|---|
| HIGH | Trích xuất rõ ràng, đúng part number, đúng ngữ cảnh |
| MEDIUM | Có dữ liệu nhưng cần kiểm tra điều kiện |
| LOW | Nhận diện được nhưng chưa chắc chắn |
| UNVERIFIED | Không đủ bằng chứng |

**LOW và UNVERIFIED không tự động trở thành design requirement.**

---

## 4. Evidence model

```python
@dataclass
class CurrentEvidence:
    reference: str
    manufacturer: str
    part_number: str
    current_type: str          # absolute_maximum, recommended, peak, ...
    value_a: float
    unit: str
    operating_condition: str
    min_typ_max: str           # min, typ, max
    source_document: str
    datasheet_revision: str
    page: str
    source_text: str
    extraction_method: str
    confidence: str            # HIGH, MEDIUM, LOW, UNVERIFIED
    validation_status: str     # CONFIRMED, SUGGESTED, NOT_VERIFIED, REJECTED
    user_confirmed: bool
```

**Mỗi value có thể truy ngược nguồn:** document, page, source text.

---

## 5. Extraction

### 5.1 Text extraction

```python
records = extract_currents_from_text(
    "Continuous output current 3 A",
    reference="U1",
    part_number="LM2596",
    page="7",
)
```

**Regex:** `(\d+(?:\.\d+)?)\s*(m?A|µA|uA|mA|A|amps?|...)`

**Type detection:** Từ khóa trong dòng:
- "absolute maximum" → absolute_maximum
- "continuous" → continuous
- "peak"/"pulsed" → peak
- "supply"/"quiescent" → supply
- "recommended" → recommended

### 5.2 PDF extraction

```python
records = extract_pdf_currents(
    Path("datasheet.pdf"),
    reference="U1",
    part_number="LM2596",
)
```

**pypdf 7.3.1** đã cài. PDF scan không có text layer → trả empty (không OCR).

---

## 6. Part number matching

| Method | Ví dụ | Độ tin cậy |
|---|---|---|
| `exact` | "LM2596S-5" == "LM2596S-5" | Cao |
| `alias` | "LM2596S-5" vs "TI-LM2596S-5" | Cao |
| `suffix` | "LM2596" vs "LM2596S-5" | Trung bình |
| `family` | "LM2596S-5" vs "LM2596" | Trung bình |
| `none` | Không match | — |

**Fuzzy match không bao giờ được trả về** — match không chắc chắn cần user xác nhận.

---

## 7. User verification

```python
# Confirm
confirm_evidence(record, user_confirmed=True, confidence="HIGH")

# Reject
confirm_evidence(record, user_confirmed=False)
```

**Quy tắc:**
- Confirmed + continuous/recommended + HIGH/MEDIUM → CONFIRMED, usable
- Confirmed + absolute_max/peak/supply → SUGGESTED, không usable
- Rejected → REJECTED, không usable

---

## 8. Integration với M22.2

```python
# Từ datasheet evidence → design currents
currents = design_currents(evidence)  # {"U1": 3.0}

# Từ design currents → net class
spec = build_net_class(NC_HIGH_CURRENT, ["/VIN"], currents["U1"], config)
```

**Chỉ dùng dữ liệu đã confirmed.** Unconfirmed → không feed vào net class.

---

## 9. Tests — 42 tests

| Nhóm | Số test |
|---|---|
| Unit conversion | 4 |
| Text extraction | 11 |
| Evidence model | 8 |
| Confirmation | 5 |
| Design currents | 3 |
| Part matching | 7 |
| Summary | 1 |
| Integration M22.2 | 2 |
| PDF | 2 |

**Kết quả:** 42 passed

---

## 10. Hạn chế

| Hạn chế | Ghi chú |
|---|---|
| Chưa có OCR | PDF scan không extract được |
| Chưa có table extraction | Chỉ text regex |
| Chưa có CLI command | Chưa có `phase1 datasheet` |
| Chưa có GUI verification | CLI only |
| Chưa có datasheet PDF mẫu | Không có file test thật |
| Chưa cache extraction | Parse lại mỗi lần |
