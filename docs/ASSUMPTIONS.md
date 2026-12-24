# Assumptions

Values in CodeZero that are design choices, not measurements or published standards.
Each one needs review by a clinician or the 108 service before real use.

| Assumption | Default | Setting | Why |
|---|---|---|---|
| Max bypass time: most extra driving minutes past the nearest facility to reach a trauma-capable hospital | 20 min | `CODEZERO_MAX_BYPASS_MIN` | Past this, the app recommends stabilising at the nearest facility, then transferring. The number is ours and has not been clinically validated. |
| "Trauma-capable" means a CT scan and at least one open ICU bed | fixed rule | - | A missing blood bank or neurosurgery lowers the score but does not rule a hospital out. |
| Scoring weights for tier, drive time and capabilities | fixed | - | Hand-chosen. No sensitivity analysis has been done. |
