# M22.1 — User Override Engine

**Ngày:** 2026-12-09  
**Trạng thái:** Hoàn thành

---

## 1. Mục tiêu

Cho phép người dùng điều chỉnh Functional Block Assignment mà không bị
automatic classification ghi đè.

---

## 2. Kiến trúc

### 2.1 Điểm tích hợp

```
_stage_blocks(ctx):
    assignments = classify_blocks(components, topology, config)   # automatic
    overrides = load_overrides(ctx.options.override_path)         # M22.1
    if overrides.overrides:
        assignments, conflicts = apply_overrides(
            assignments, overrides, known_blocks
        )
        ctx.extras["override_conflicts"] = conflicts
    return build_hierarchy(components, nets, assignments, config)
```

**Lý do chọn điểm này:**
- Sau automatic classification → không phá logic M05
- Trước build_hierarchy → downstream nhận assignments đã override
- `BlockAssignment` là dataclass đơn giản, dễ mở rộng

### 2.2 Priority

| Priority | Source | Ghi đè bởi |
|---|---|---|
| 1 | `user_lock` | Không ai |
| 2 | `user_override` | Chỉ user |
| 3 | `automatic` | User, datasheet |

---

## 3. Data model

### 3.1 UserOverride

```python
@dataclass
class UserOverride:
    reference: str
    assigned_block: str
    original_block: str = ""
    source: str = "user_override"   # user_lock, user_override, automatic
    locked: bool = False
    excluded: bool = False
    user_note: str = ""
    timestamp: str = ""             # tự động nếu không có
    evidence: list[str] = []
```

### 3.2 OverrideSet

```python
@dataclass
class OverrideSet:
    overrides: dict[str, UserOverride] = {}
    schema_version: int = 1
```

### 3.3 BlockAssignment mở rộng

```python
@dataclass
class BlockAssignment:
    ...
    source: str = "automatic"   # MỚI
    locked: bool = False        # MỚI
```

---

## 4. Persistence

**File:** `block_overrides.yaml` (project-level)

```yaml
schema_version: 1
override_count: 1
overrides:
- reference: U1
  assigned_block: PROTECTION
  original_block: DC_DC_CONVERTER
  source: user_lock
  locked: true
  excluded: false
  user_note: test lock
  timestamp: '2026-12-09T14:04:43.992484+00:00'
  evidence: []
```

**Đặc điểm:**
- Schema version 1
- Load/save qua `load_overrides()` / `save_overrides()`
- Missing file → empty set (không lỗi)
- Bad schema → `OverrideError`

---

## 5. Conflict detection

| Conflict | Khi nào | Xử lý |
|---|---|---|
| `MISSING_COMPONENT` | Override cho component không có trong netlist | Giữ override, báo conflict |
| `UNKNOWN_BLOCK` | Override target block không tồn tại | Giữ override, báo conflict |

**Nguyên tắc:** Không tự động xóa override khi phát hiện conflict. Giữ dữ liệu và thông báo rõ ràng.

---

## 6. CLI

```bash
# Assign
phase1 override U1 --block PROTECTION

# Lock (không bị automatic ghi đè)
phase1 override U1 --block PROTECTION --lock

# Unlock
phase1 override U1 --unlock

# Exclude khỏi mọi block
phase1 override U1 --exclude

# Reset về automatic
phase1 override --reset U1

# Liệt kê
phase1 override --list

# Dùng trong pipeline
phase1 analyze project.kicad_sch --override-file block_overrides.yaml
```

---

## 7. Kết quả thực tế

**Test trên power_module:**

```bash
phase1 override U1 --block PROTECTION --lock --override-file overrides.yaml
phase1 analyze power_module.kicad_sch --override-file overrides.yaml
```

**Kết quả:** U1 (LM2596) chuyển từ `DC_DC_CONVERTER` sang `PROTECTION` trong `functional_blocks.json`.

---

## 8. Tests — 31 tests

| Nhóm | Số test |
|---|---|
| Model | 4 |
| File round trip | 5 |
| Apply overrides | 9 |
| build_override | 4 |
| CLI | 8 |
| Pipeline integration | 2 |

**Kết quả:** 31 passed

---

## 9. Backward compatibility

| Hạng mục | Trạng thái |
|---|---|
| Không có override file | Workflow cũ chạy nguyên |
| `BlockAssignment` | Field mới có default |
| `AnalysisOptions` | `override_path` optional |
| CLI | Command mới, không đổi cũ |
| M05 tests | 51 passed (không regression) |

---

## 10. Hạn chế

| Hạn chế | Ghi chú |
|---|---|
| Chưa có GUI override | CLI only |
| Chưa có re-evaluation tự động | Override áp dụng mỗi lần chạy |
| Chưa có audit trail đầy đủ | Có timestamp + note, chưa có history |
| Chưa detect schematic change | Override giữ nguyên, conflict báo nếu component mất |
