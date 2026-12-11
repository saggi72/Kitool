# Data Source Verification — M25.1

**Ngày:** 2026-12-11
**Phương pháp:** HTTP request thật, ghi lại status code.

---

## 1. Script verification

| Script | Chức năng | Output |
|---|---|---|
| `tests/demo_circuits/verify_dataset_sources.py` | Kiểm tra 15 URL ứng viên | `data/catalog/source_verification.json` |
| `tests/demo_circuits/search_dataset_apis.py` | GitHub + HF API search | `data/catalog/api_search_results.json` |
| `tests/demo_circuits/verify_candidates.py` | Fetch metadata + README | `data/catalog/candidate_details.json` |

---

## 2. Kết quả URL verification

| ID | URL | Status | Kết quả |
|---|---|---|---|
| DS-001 | github.com/tarikul-islam/DeepPCB | 404 | NOT_VERIFIED |
| DS-002 | github.com/IITBM/PCB-DSLR | 404 | NOT_VERIFIED |
| DS-003 | github.com/coalballj/PCB-DATASETS | 404 | NOT_VERIFIED |
| DS-004 | github.com/pku-icst-mipl/PKU-Market-PCB | 404 | NOT_VERIFIED |
| DS-005 | trust-hub.org | 0 | NOT_VERIFIED |
| DS-006 | zenodo.org/records/13329417 | 200 | REACHABLE |
| DS-007 | zenodo.org/records/10943139 | 200 | REACHABLE |
| DS-008 | universe.roboflow.com | 403 | HTTP_ERROR |
| DS-009 | huggingface.co/datasets?search=pcb | 200 | REACHABLE |
| DS-010 | kaggle.com/datasets?search=pcb+defect | 200 | REACHABLE |
| DS-011 | paperswithcode.com | 200 | REACHABLE |
| DS-012 | github.com/opencv/opencv | 200 | REACHABLE |
| DS-013 | zenodo.org/records/13329417 | 200 | REACHABLE |
| DS-014 | data.mendeley.com | 200 | REACHABLE |
| DS-015 | docs.ultralytics.com/datasets | 200 | REACHABLE |

**Ghi chú:** Các URL GitHub tôi đoán ban đầu đều 404 — đúng như yêu cầu không bịa nguồn. Nguồn thật được tìm qua API search.

---

## 3. Kết quả API search

### GitHub Search API

- 6 query, 40+ repo trả về
- Repo nổi bật: `chinthysl/AXI_PCB_defect_detection` (64 stars, MIT)
- Nhiều repo license NONE → loại

### Hugging Face API

- 4 query, 25+ dataset trả về
- Dataset nổi bật: `ParsaVictor/pcb-solder-defect-detection` (3393 dl)
- Dataset tốt nhất: `P-E-R-O/unified-pcb-components-24c` (CC-BY-4.0)

---

## 4. Kết quả verify chi tiết

### GitHub (9 repo)

| Repo | Stars | License | Size | README |
|---|---|---|---|---|
| wangshnegqi/pcb-component-detection-dataset-yolo | 5 | NOASSERTION | 140 MB | Fetched |
| olegofriendz/yolov8-pcb-detection | 2 | MIT | 1.5 GB | Fetched |
| chinthysl/AXI_PCB_defect_detection | 64 | MIT | 4.2 MB | Fetched |
| ismh16/PCBA-Dataset | 47 | NONE | 15.8 MB | Fetched |
| VanillaHours/pcbDefectDetectionYOLO | 26 | MIT | 1.5 MB | Fetched |
| ChungKein4320/pcb-defect-detection-benchmark | 5 | NONE | 17.9 MB | Fetched |
| ajosegun/PCBQualityControl | 9 | NONE | 69.4 MB | Fetched |
| gnmtdt/PCB-IND | 4 | NOASSERTION | 20 KB | Fetched |
| IACA-Electronique/PCB-oriented-object-detection-for-Hailo | 0 | GPL-3.0 | 2.2 MB | Fetched |

### Hugging Face (8 dataset)

| Dataset | Downloads | License | README |
|---|---|---|---|
| ParsaVictor/pcb-component-detection | 492 | other | Fetched |
| tutitata/PCB_COMPONENTS_LABELLED | 2458 | UNKNOWN | Fetched |
| P-E-R-O/unified-pcb-components-24c | 209 | CC-BY-4.0 | Fetched |
| LibreYOLO/printed-circuit-board | 1316 | CC-BY-4.0 | Fetched |
| keremberke/pcb-defect-segmentation | 882 | UNKNOWN | Fetched |
| RobotHuman/PCB_defect | 1486 | MIT | Fetched |
| ParsaVictor/pcb-solder-defect-detection | 3393 | other | Fetched |
| Tanishjain9/industrial-pcb-defect-detection-dataset | 1020 | MIT | Fetched |

---

## 5. Nguồn NOT_VERIFIED

| Nguồn | Lý do |
|---|---|
| DeepPCB | URL 404 |
| PCB-DSLR | URL 404 |
| HRIPCB | URL 404 |
| PKU-Market-PCB | URL 404 |
| FICS-PCB | Không truy cập được |
| Roboflow Universe search | 403 (cần JS/registration) |

---

## 6. Kết luận

- **17 nguồn verified** với metadata thật
- **6 nguồn NOT_VERIFIED** (URL sai hoặc không truy cập)
- **Không download dataset nào** — chỉ verify metadata
- **Không bịa nguồn** — mọi URL đều được HTTP request thật
