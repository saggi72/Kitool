# M25 Benchmark Report — Intelligent Placement Feedback Engine

**Ngày:** 2026-12-10
**Trạng thái:** Hoàn thành Phase 9

---

## 1. Mục tiêu

Đo hiệu năng và chất lượng pipeline M25 trên 3 demo board thật:
`power_module`, `control_module`, `signal_module`.

Pipeline đo:

1. Analyze PCB (pcbnew bridge)
2. Interpret finding (synthetic region finding trên footprint movable đầu tiên)
3. Generate candidates
4. Validate hard constraints
5. Rank + Pareto
6. Baseline vs optimized dispersion

---

## 2. Kết quả

| Board | FP | FB | Gen | Rej | Valid% | Execution | Base (mm) | Opt (mm) | Improved | Pareto | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|
| power_module | 12 | 1 | 3 | 5 | 37.5% | NO_IMPROVEMENT | 8.70 | 8.70 | False | 1 | 1062 |
| control_module | 10 | 1 | 8 | 0 | 100.0% | COMPLETED | 6.35 | 6.16 | True | 2 | 1235 |
| signal_module | 10 | 1 | 8 | 0 | 100.0% | COMPLETED | 11.04 | 10.83 | True | 3 | 980 |

**Trung bình:** 1092 ms/board, valid rate 79.2%.

---

## 3. Phân tích

### 3.1 Candidate generation — hoạt động

- control_module và signal_module: 8/8 candidate hợp lệ (100%).
- power_module: 3/8 hợp lệ (37.5%) — 5 candidate bị reject do collision
  với footprint lân cận (board dày đặc hơn).

### 3.2 Hard constraint validation — đúng

Candidate bị reject có lý do rõ ràng (collision, board boundary). Không
có candidate vi phạm nào lọt vào ranking.

### 3.3 Baseline vs optimized — đo thật

- control_module: dispersion 6.35 → 6.16 mm (cải thiện 0.19 mm).
- signal_module: dispersion 11.04 → 10.83 mm (cải thiện 0.21 mm).
- power_module: không cải thiện → báo NO_IMPROVEMENT trung thực.

### 3.4 Pareto front

- power_module: 1 candidate non-dominated.
- control_module: 2 candidate.
- signal_module: 3 candidate.

Trade-off giữa grouping/routing/congestion được bảo tồn.

---

## 4. Hạn chế

| Hạn chế | Ảnh hưởng | Hướng cải thiện |
|---|---|---|
| Finding synthetic | Chưa dùng finding M24 thật trên ảnh | Kết nối M24 → M25 end-to-end |
| Routing chỉ estimate | Chưa verify route thật | Tích hợp M23 autorouting |
| Group từ net đơn giản | Dependency có thể thiếu | Dùng schematic connectivity |
| Chỉ 1 finding/board | Chưa test multi-finding | Benchmark multi-finding |

---

## 5. Kết luận

Pipeline M25 hoạt động end-to-end trên board thật:

- ✅ Candidate generation + validation đúng
- ✅ Ranking + Pareto hoạt động
- ✅ Baseline vs optimized đo thật, không fake
- ✅ NO_IMPROVEMENT trung thực khi không cải thiện
- ✅ PCB gốc không bị sửa
