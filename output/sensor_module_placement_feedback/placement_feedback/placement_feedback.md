# Placement Feedback Report (M25)

**Execution status:** COMPLETED
**Mode:** RECOMMEND_ONLY
**Stopping reason:** A measurable improvement was found.

## Summary

- Feedbacks: 55
- Generated candidates: 51
- Rejected candidates: 11
- Pareto front: CAND-0006
- Selected: CAND-0006

- board: sensor_module

## Baseline vs optimized

- Mean dispersion before: 20.742 mm
- Mean dispersion after: 20.502 mm
- Improved: True

## Selected candidate

- Component: U1
- From: (119.19, 34.53) mm
- To: (117.19, 36.53) mm
- Score: 0.326
- Objectives: {'routing': 0.3263173884830195, 'congestion': 0.0}

## Rejected candidates

- CAND-0004 (U1): The footprint leaves the board outline.
- CAND-0009 (J2): The footprint leaves the board outline.
- CAND-0011 (J2): The footprint leaves the board outline.
- CAND-0012 (J2): The footprint leaves the board outline.
- CAND-0013 (J2): Courtyard collides with D2.
- CAND-0024 (U1): The footprint leaves the board outline.
- CAND-0025 (U1): The footprint leaves the board outline.
- CAND-0043 (R5): Courtyard collides with R4.
- CAND-0048 (D1): Courtyard collides with D2.; Courtyard collides with Q1.
- CAND-0051 (D1): Courtyard collides with Q1.
- CAND-0052 (D1): Courtyard collides with D2.

## Limitations

Rule-based placement feedback only. The original PCB is never modified. Routing impact is estimated, not verified. A candidate that does not measurably improve the baseline is reported as NO_IMPROVEMENT, never as an improvement.
