# Assumptions

Values in CodeZero that are design choices, not measurements or published standards.
Each one needs review by a clinician or the 108 service before real use.

| Assumption | Default | Setting | Why |
|---|---|---|---|
| Max bypass time: most extra driving minutes past the nearest facility to reach a trauma-capable hospital | 20 min | `CODEZERO_MAX_BYPASS_MIN` | Past this, the app recommends stabilising at the nearest facility, then transferring. The number is ours and has not been clinically validated. |
| "Trauma-capable" means a CT scan and at least one open ICU bed | fixed rule | - | A missing blood bank or neurosurgery lowers the score but does not rule a hospital out. |
| Scoring weights for tier, drive time and capabilities | fixed | - | Hand-chosen. No sensitivity analysis has been done. |
| Airway/cardiac exception: "not breathing", "no pulse" or choking sends the patient to the nearest facility, whatever its capabilities | on | - | Phrase matching, not diagnosis. The Tamil, Hindi and Odia phrases have not been checked by native-speaking clinicians. |
| Unclear negation keeps the finding | on | - | Over-triage is treated as safer than missing an injury. |
| Preset hospitals are only considered when they are within 40 km (straight line) of the crash | 40 km | `PRESET_RADIUS_KM` in `geo_live.py` | Stops a crash elsewhere in India being sent to a demo hospital. |
| Preset hospital capabilities (CT, ICU beds, blood bank, neurosurgery) | demo data | `hospitals_tpl.json` | Illustrative values. They have not been confirmed with the hospitals. |
| Hospitals found on the live map have unknown capabilities | always | - | They are listed but never chosen as a trauma centre. Only the airway exception can send a patient to one. |
| Drive time without a routing service: straight line x 1.25 at 42 km/h | fixed | `geo_live.py` | Rough estimate, labelled `ESTIMATE` in the data. |
| Heavy rescue (VEERA-type) is requested for heavy trucks or a reported entrapment, never for G-force alone | rule | - | Our rule, not an official VEERA dispatch criterion. |
| Ambulance-to-scene time | 10 min | `CODEZERO_SCENE_ETA_MIN` | Assumed, and labelled "assumed" on every screen. If real bases are added to `ambulance_bases.json`, the nearest one is used instead. The file ships empty because we have no verified base locations. |
| Hospital arrival = scene leg + drive to hospital | - | - | Leaves out time spent treating and loading the patient at the scene, so real arrival will be later. |
| CT starts 6 min after arrival, or 8 after an extrication | fixed | `tpl_router.py` | Assumed handover time with a pre-alerted scanner. |
