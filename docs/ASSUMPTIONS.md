# Assumptions

Values in CodeZero that are design choices, not measurements or published standards.
Each one needs review by a clinician or the 108 service before real use.

| Assumption | Default | Setting | Why |
|---|---|---|---|
| Max bypass time: most extra driving minutes past the nearest facility to reach a trauma-capable hospital | 20 min | `CODEZERO_MAX_BYPASS_MIN` | Past this, the app recommends stabilising at the nearest facility, then transferring. The number is ours and has not been clinically validated. |
| What a patient needs: always a CT scan and an open ICU bed. GCS 12 or less, or a head, brain or spinal injury, adds neurosurgery. Severe bleeding, suspected hemorrhage or systolic BP below 90 adds a blood bank | fixed rule | `required_capabilities` in `tpl_router.py` | Our rule, not a clinical standard. If no hospital within the limit has all of these, the nearest one with CT and an open ICU bed is used and flagged for a second transfer. Chest and cardiac cases add nothing, because the hospital data has no cath lab or cardiac field. |
| TPL-1 bonus | worth 3 min of drive time | `TPL1_BONUS_MIN` in `tpl_router.py` | Hand-chosen, so that trauma tier only breaks near ties. |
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
| Manual entry time for one report | 40 min | `ASSUMED_MANUAL_ENTRY_MIN` in `edar_compiler.py` | Assumed, not measured. We do not claim this time is saved. |
| eDAR severity wording | from triage tier | `edar_compiler.py` | Provisional labels chosen by us, not an official iRAD classification. |
| Blackspot flag and police station | fixed per corridor | `edar_compiler.py` | Demo values used within 40 km of a preset corridor point. Elsewhere the fields say "Unmapped". |
| Map lookup cut-off | 4 s | `geo_live.py` | Slow or failed lookups fall back to preset hospitals with straight-line drive times, and the screen says so. |
| Rate limit | 60 changes per minute | `CODEZERO_RATE_LIMIT_PER_MIN` | Per client address. Devices going through the Vite server share one address. |
| Access control | none | - | Anyone on the same network can open every view and lock the bay. Suitable for a demo only. |
| Hospital capabilities in the realistic eval set | illustrative, unverified | `benchmarks/hospitals_realistic.json` | Real locations, but we assigned tier, CT, ICU, blood bank and neurosurgery by type of hospital. Used only by the eval, never by the app. |
