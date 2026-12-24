# CodeZero — Failure Modes & Degradation Analysis

> **IIT Madras CoERS Rule #02 — Honest Failure Reporting.**
> This document lists where CodeZero fails, degrades, or depends on things we have
> not yet proven in the field. Every item is tagged with its **implementation status**
> so that judges, clinicians and reviewers can tell what the current code actually does
> apart from what we plan to build.

| Status tag | Meaning |
|---|---|
| ✅ **Implemented** | Present in `backend/app/` and exercised by `backend/benchmarks/run_eval.py` |
| 🟡 **Partial** | Some logic exists; key parts are missing or simulated |
| 🔴 **Planned** | Design only. **No code in this repository yet** |

---

## 0. Scope of the current prototype (read this first)

Before the individual failure modes, here are the limits of the prototype as a whole:

| Area | What the code does today | What it does **not** do |
|---|---|---|
| Voice triage | Regex/keyword extraction over **text transcripts** passed in the request (`voice_triage.py`) | No real ASR model, no audio processing, no measured word-error-rate (WER) |
| Speech clarity | `speech_clarity_ratio` (300–3400 Hz energy ratio, 0.0–1.0) + 1-Tap Visual Icons | Does not claim calibrated microphone dB SPL |
| Hospital data | Static `hospitals_tpl.json` (6 hospitals, 2 corridors) | No live bed or CT data, no hospital heartbeat, no traffic-aware ETA. Capability values are illustrative |
| Sanjaya blackspot | `sanjaya_blackspot_flag` is `True` with a fixed demo ID for any crash within 40 km of a preset corridor point, and `False` elsewhere | No geospatial lookup against a real blackspot registry |
| Manual entry time | `ASSUMED_MANUAL_ENTRY_MIN = 40` is a **fixed assumption** | Not measured against real constable workflows |
| Transport | REST + WebSocket only | No SMS, USSD or offline mode |

The benchmark shows that the **engines follow their rules on synthetic inputs**. It is
**not** clinical or field validation. See §6.

---

## 1. Loud Highway Environments (Monsoon Rain, Air Horns, Engine Roar)

**Status:** ✅ Dual-Mode Input (Voice + 1-Tap Visual Emergency Icons) + Speech-Band Clarity Fallback (`< 35%`) · 🔴 Offline IVR/SMS keypad triage

### 1.1 The problem
Indian highway crash scenes are loud. Heavy rain on vehicle bodies, idling diesel trucks,
two-stroke autos, and multi-tone **air horns** can easily mask human speech at a roadside
phone microphone. Consumer smartphone microphones are uncalibrated (AGC varies wildly by
device), so relying on a claimed calibrated dB SPL threshold is fragile. Worse, when
background noise masks speech:

- **ASR systems substitute plausible words.** Under heavy masking, speech recognisers
  tend to produce fluent but wrong text rather than blanks.
- **Unguarded LLM post-processing makes it worse.** An LLM asked to extract vitals from a
  corrupted transcript can **invent normal vitals**, risking a dangerous downgrade to a PHC.

### 1.2 What CodeZero does (implemented)
In [`voice_triage.py`](../backend/app/engines/voice_triage.py) and [`useSpeechClarityMonitor.ts`](../frontend/src/hooks/useSpeechClarityMonitor.ts):

```
SPEECH_CLARITY_THRESHOLD       = 0.35   # 300-3400 Hz speech band vs. broadband ratio
FALLBACK_EXTRACTION_CONFIDENCE = 0.54
```

- **Always-Accessible 1-Tap Visual Emergency Icons:** Bystanders and paramedics can tap
  deterministic icons (`Trauma/Bleeding`, `Unconscious`, `Multi-Vehicle`, `Cardiac/Breathing`)
  at any time with zero voice input required.
- **Lightweight Speech-Band Clarity Check:** Using standard Web Audio `AnalyserNode`
  frequency bins (`300–3400 Hz` vs. broadband energy), if `speech_clarity_ratio < 0.35` and
  no visual icons are selected yet, **the noisy transcript is not parsed**.
- `extraction_confidence` is pinned at **0.54**, `fallback_triggered = True`, the UI
  prompts the user to tap **1-Tap Visual Emergency Icons**, and vitals default to
  conservative **kinematic G-force inference** (`peak_g_force`, `rollover_detected`,
  vehicle class) so critical cases still bypass PHCs.
- The ER checklist item `ER-CHK-04` tells the receiving team to **manually re-verify
  GCS/BP at the door**.

**Benchmark evidence** (`run_eval.py`, Cohort D, clarity `10–32%`, n = 25): fallback rate
100%, confidence = 0.54 in 100% of cases, false-fallback rate in Cohorts A–C (`>= 48%`)
0%. Boundary probes: `34%` → fallback, **`35%` → no fallback**, `36%` → no fallback.

### 1.3 Honest limitations
- **35% clarity ratio and 0.54 confidence are design constants, not field-calibrated WER curves.**
  We have **not** measured ASR WER across Tamil, Odia, Hindi, or Indian English in real
  roadside monsoon audio.
- **Broadband energy ratio is a lightweight heuristic, not a calibrated acoustic instrument.**
  In-band tonal horns (inside `300–3400 Hz`) can still corrupt speech while keeping the ratio
  above 35%—which is why **1-Tap Visual Emergency Icons remain always accessible** regardless
  of the clarity indicator.
- **Kinematic inference has no patient-specific information.** It deliberately over-triages
  high-G impacts to avoid missing critical trauma, which can consume TPL-1 capacity (see §5.1).

### 1.4 Planned mitigation (not implemented)
🔴 **DTMF / SMS keypad triage.** When the gate trips, the dispatcher IVR switches to keypad
input, which is not affected by acoustic noise:
`"Press 1 if the person is awake and talking, 2 if they respond only to pain, 3 if no response"`
→ AVPU, mapped to an approximate GCS band. A follow-up asks about bleeding
(`1 = none, 2 = steady, 3 = spurting/pooling`). DTMF tones survive noise and low-bitrate
codecs much better than speech, but they need a cooperative and literate bystander.

---

## 2. Rural Cellular Dead Zones & 2G/EDGE Packet Loss

**Status:** 🔴 Planned — the current backend has **no offline or low-bandwidth path**

### 2.1 The problem
Many crash-prone stretches outside city limits (ghat sections, forest belts, single-lane
state-highway links, long stretches between towns on NH-16) have patchy 4G and
drop to 2G/EDGE or no data at all. In those conditions:

- The `/ws` WebSocket needs a persistent TCP connection. With high packet loss and
  multi-second RTTs, the handshake times out or the socket keeps reconnecting.
- `POST /api/crash/trigger` sends a JSON body of roughly 1–2 KB (more with
  transcripts). On EDGE with retransmits, this can take tens of seconds or fail.
- The current backend **has no retry queue, no store-and-forward and no SMS channel**.
  **If the HTTP request fails, the crash is never reported to CodeZero.**

### 2.2 Planned mitigation: 140-byte SMS / USSD crash packet
GSM SMS works on 2G signalling channels even when data does not. One binary SMS carries
**140 bytes**. Proposed layout (≈ 32 bytes of structured data, the rest optional):

| Bytes | Field | Encoding |
|---|---|---|
| 1 | Protocol version + packet type | uint8 |
| 4 | Incident short ID | uint32 |
| 4 | Unix timestamp (UTC) | uint32 |
| 4 | Latitude | int32, degrees × 10⁶ |
| 4 | Longitude | int32, degrees × 10⁶ |
| 2 | Peak G | uint16, G × 100 |
| 1 | Flags (rollover, heavy-vehicle, noise-gate, airbag, …) | bitfield |
| 1 | Vehicle class | enum |
| 1 | Speech clarity ratio (0-100%) | uint8 |
| 1 | Corridor / state code | enum |
| 1 | AVPU / GCS band (from DTMF, if any) | uint8 |
| 2 | Systolic / diastolic (if known) | 2 × uint8 |
| 1 | Language code | enum |
| 2 | CRC-16 | uint16 |
| ≤ 111 | Optional short free-text / caller callback hash | ASCII |

The backend would decode this into a `CrashTriggerRequest` with an empty transcript.
Because there is no voice data, it would run the **kinematic fallback path** (§1.2).

### 2.3 Honest limitations of the plan
- SMS delivery is **best-effort and can be delayed by minutes** when the network is
  congested. It is a backup channel, not a real-time one.
- Bulk/A2P SMS in India is subject to TRAI DLT registration and template rules. A crash
  SMS gateway needs regulatory setup we have not done.
- USSD sessions time out quickly and are hard to use on smartphones with a confused
  bystander.
- In a **complete** dead zone (no 2G signalling), nothing works except later
  store-and-forward when the phone reconnects. The Golden Hour may already be gone by
  then.
- The receiving hospital and the 108 ambulance also need connectivity to receive
  updates. CodeZero cannot fix their links.

---

## 3. Stale Hospital ICU / CT-Scanner Availability Telemetry

**Status:** 🟡 Routing logic implemented on **static** data · 🔴 heartbeat TTL and paramedic override planned

### 3.1 The problem
`tpl_router.py` trusts `has_ct_scan`, `icu_beds_available` and `has_neurosurgery` exactly
as given. Today those values come from a **static JSON file**. In real life:

- A CT scanner can go down (tube failure, power cut, contrast shortage, technician off
  shift) with **no update** to any central system.
- ICU beds fill between the routing decision and arrival (a 14–23 min ETA in our
  dataset).
- The neurosurgeon on call may be in theatre already.

**Worst case:** CodeZero rejects the nearby PHC (correctly) and sends a CRITICAL TBI
patient 14 minutes to a TPL-1 centre whose CT went offline 10 minutes earlier. The
patient then needs exactly the **secondary transfer** CodeZero was designed to prevent,
but now from a point further away.

### 3.2 Planned mitigation (not implemented)
- 🔴 **Heartbeat with TTL expiry.** Each hospital (HMIS integration or a 1-tap nurse
  dashboard) sends `{ct_online, icu_free, neuro_on_call}` every few minutes. If a
  hospital has **not pinged within 15 minutes**, its capabilities are automatically
  **downgraded** (`has_ct_scan → unknown`, `icu_beds_available → 0`), so the router
  treats it as unverified and prefers a verified alternative.
- 🔴 **Pre-arrival confirmation.** The ER pre-alert (`ER-CHK-01`: "lock CT gantry") becomes
  a two-way handshake. If the hospital does not acknowledge within N minutes, re-route.
- 🔴 **Paramedic 1-tap override.** The 108 crew can tap "Divert" with a reason code. This
  re-runs routing with that hospital excluded and is logged for audit.

### 3.3 Honest limitations
- Heartbeats are only as truthful as the person or system sending them. Hospitals can
  have an incentive to over- or under-report capacity.
- Downgrading on TTL expiry can **wrongly exclude** a fully working apex centre with a
  network outage. That trades staleness risk for availability risk.
- Real ETA depends on traffic, toll plazas, diversions and median openings. Our ETAs are
  static numbers and do not account for any of these.
- With 3 hospitals per corridor, if the only TPL-1 centre is marked down, the fallback
  for a head injury is a TPL-2 centre without neurosurgery, flagged for a second transfer (see §5.4).
  **The system cannot create trauma capacity that does not exist.**

---

## 4. Bystander Smartphone Sensor False Positives (Hard Braking / Pothole Drop)

**Status:** 🔴 Planned — the backend **assumes `peak_g_force` is already a confirmed crash**

### 4.1 The problem
If crash detection runs on a phone (the rider's phone in a pocket, a phone on a dashboard
mount, or a bystander's phone used to report), the accelerometer sees many events
that are not crashes:

| Event | Typical signature | Why it fools a naïve threshold |
|---|---|---|
| Phone dropped on road/floor | Very high, **very short** spike (a few ms), then rest | Peak can be far above 4 G, larger than many real crashes |
| Severe pothole / speed-breaker at speed | Sharp vertical spike, vehicle keeps moving | > 4 G vertical, but forward speed stays the same |
| Hard braking | Sustained ~0.8–1.0 G longitudinal | Long duration, but low magnitude |
| Phone thrown on seat / bag | Spike + tumble | Gyroscope tumble can look like rollover |

There is also a **hardware limit**: many phone accelerometers saturate at **±8 G or
±16 G**. Our Cohort C range (8.0–10.5 G) and Scenario 2 (9.1 G) could be **clipped** on
±8 G sensors, which would make the true peak unknown.

The current `CrashTriggerRequest` takes `peak_g_force` and `rollover_detected` as
given. **A single > 4 G spike from a dropped phone, sent to the API, would start a full
dispatch**: legal certificate, ambulance pre-alert, ER checklist and eDAR packet.

### 4.2 Planned mitigation (not implemented)
- 🔴 **Multi-sensor confirmation.** A crash event needs agreement between several
  sensors, not one peak:
  1. **Sustained deceleration**: magnitude above threshold for a meaningful window
     (tens of ms or more), not a single-sample spike.
  2. **Speed collapse**: GPS speed goes from highway speed to near zero within seconds.
  3. **Orientation change / tumble** (gyroscope) for rollover. This must be separated
     from "phone tumbling alone" by checking that GPS speed also collapsed.
  4. **Post-event stillness** or a spike in acoustic energy (impact sound).
- 🔴 **10-second audio + haptic cancellation prompt.** On a suspected crash, the phone
  vibrates and plays a loud countdown: *"Crash detected. Dispatching help in 10 seconds.
  Say 'cancel' or tap to stop."* If nobody responds, dispatch proceeds. This is the
  same pattern used by commercial crash-detection features.

### 4.3 Honest limitations
- **A cancellation window costs time** for a real victim. 10 s is small next to the
  Golden Hour, but it is not zero.
- An unconscious victim cannot cancel, which is intended. A **conscious but panicking**
  person may cancel by mistake, which is a false negative.
- Two-wheeler crashes often end with the phone thrown away from the rider. The
  phone's sensors then describe the **phone's** path, not the patient's injuries.
- We have **no labelled dataset** of Indian two-wheeler crash vs. pothole accelerometer
  traces. Any thresholds we pick before such a dataset exists are guesses.

---

## 5. Additional Failure Modes Found by the Benchmark

These came out of `backend/benchmarks/run_eval.py` and are reported for completeness.

### 5.1 Minor injuries skip clinics that could treat them
Every patient, whatever their triage tier, is sent to a hospital with CT and an open ICU bed.
Among those the router takes the shortest drive, with a 3 minute bonus for TPL-1, so tier no longer
pulls minor cases past a nearer capable hospital. They still skip a clinic that could treat them.
At scale this would **crowd larger ERs with minor injuries**. *Fix direction:* a lower bar for
MODERATE and LOW cases, set by clinicians.

### 5.2 Entrapment that nobody reports
The rescue unit is requested for heavy-truck crashes or when the caller or crew reports
entrapment. G-force alone no longer triggers it, because high-G two-wheeler and car
crashes rarely involve cabin entrapment. The cost is that an occupant who is trapped but
not reported as trapped is **missed**. The benchmark cannot show this: its label and the
rule are both "heavy truck".

### 5.3 Rule-based triage is brittle to phrasing
The voice triage engine recognises a **fixed vocabulary** (`"GCS 8"`, `"BP 88/54"`,
`"severe head bleed"`, a few Tamil/Odia phrases). Paraphrases like *"BP is
eighty-eight over fifty-four"*, *"responds to pain only"* or code-switched
Tanglish/Odia-English will **fall through to defaults**. Cohort B/C transcripts in the
benchmark use the supported vocabulary, so their under-triage rate in §6 does **not**
reflect real-world speech variety. Negation handling ("not unconscious", "no bleeding") is
also pattern-based, and unclear cases keep the finding.

### 5.4 When no hospital in range has everything the patient needs
The router takes the first rung that applies:
1. A hospital with everything needed, within the bypass limit.
2. The **nearest** hospital with CT and an open ICU bed, within the limit. The banner names what is missing
   and says to expect a secondary transfer and alert the receiving ER and 108.
3. The nearest facility first, then a transfer to a hospital with everything needed. If no known hospital
   has everything, nothing is chosen and the answer is "call 108".

What can still go wrong:
- **Rung 2 accepts a second transfer.** A head injury can reach a hospital that cannot operate on it. The
  order of the rungs is our choice and has not been reviewed by a clinician.
- **Rung 2 takes the nearest,** even if a hospital slightly farther away is missing less.
- **Rung 3 can still stop at a clinic with no CT.** This happens near Tangi in the realistic set, where every
  hospital with CT and ICU is past the limit.
- **An airway or cardiac emergency skips the ladder** and goes to the nearest facility, whatever it has.

How often each rung was used in the realistic set is in §6.

---

## 6. How to read the benchmark numbers

<!-- metrics:start (generated by frontend/scripts/sync-metrics.mjs) -->
100 synthetic incidents, seed 2027. These check that the rules do what we wrote. They are not clinical or field results.

| Metric | Result | What it does and does not show |
|---|---|---|
| **Rule-conformance: router** (critical cases sent to a hospital listed with CT and an open ICU bed) | 75/75 (100.0%), 15.0 min mean drive | Synthetic and partly circular: the router and the check share the CT/ICU rule on the same 6 hospitals. Not clinical evidence |
| Baseline: nearest facility | 0/75 (0.0%), 5.5 min mean drive | The nearest facility in both demo corridors is a clinic with no CT |
| Baseline: 2nd hospital in file order | 75/75 (100.0%), 15.0 min mean drive | The 2nd entry in both demo files is the apex centre, so a fixed pick does as well as the router |
| Baseline: nearest with CT and ICU | 75/75 (100.0%), 15.0 min mean drive | Conforms by definition. This dataset cannot show the router is better |
| Critical cases tagged below CRITICAL | 0/75 (0.0%) | Test phrases use the vocabulary the rules know |
| Non-critical cases sent to a TPL-1 centre | 25/25 | In both demo corridors the TPL-1 centre is also the nearest hospital with CT and ICU. Minor cases still skip a nearer clinic |
| Extrication trigger | 100.0% sensitivity, 100.0% specificity | Circular: the label and the rule are both "heavy truck" |
| Low-clarity fallback (below 35%) | 100.0% triggered, 0.0% false | Shows the threshold is wired correctly, not that it is the right threshold |
| eDAR fields filled | 1800/1800 | Filled, not checked for accuracy |
| Est. manual entry per report | ~40 min | Assumption, not measured. Not a saving shown by this test |
| Rule evaluation time | 0.94 ms mean, 1.14 ms p95 | Run on 2026-12-24. In-process only; no network, speech or people. Varies by machine |

#### Realistic set: 20 real hospitals, 16 highway points, 4 patient types (64 cases)

Locations are real. Capabilities are **illustrative, unverified**: we assigned them, and no hospital supplied or checked them. "Capability match" means the first hospital is listed with CT and an open ICU bed, plus neurosurgery or a blood bank when that patient needs it. Drive times assume no traffic. This is not clinical evidence.

| Strategy | Capability match | Mean drive |
|---|---|---|
| **Router** | 60/64 (93.8%) | 12.1 min |
| Nearest | 27/64 (42.2%) | 8.0 min |
| 2nd in file order | 48/64 (75.0%) | 29.2 min |
| Nearest with CT and ICU | 43/64 (67.2%) | 11.3 min |
| Nearest with what this patient needs | 64/64 (100.0%) | 14.0 min |
| Random capable (exact average) | 47.8/64 (74.7%) | 23.8 min |

**The router is not more accurate than the simple rule "nearest hospital with what this patient needs".** It matches 60/64 against 64/64. In the 60 cases where the router goes straight to its final hospital, it drives 12.7 min on average against 12.3 min for the simple rule. Its overall mean in the table also counts short first stops in the other 4. What the router adds is the explained decision and the bypass limit, not accuracy over that rule.

Read this with care:

- **The match rate is mostly built in.** The router rules out hospitals using the same listed capabilities this check reads. It can only miss when no hospital within the bypass limit has everything the patient needs.
- **The patient's needs changed the choice in 6 of 16 scenes.** In the others, all 4 patient types went to the same hospital.
- **Case types covered:** the nearest hospital with CT and ICU lacks a needed service in 21 cases, and the nearest hospital of all has CT and ICU in 44. A TPL-2 is the nearest with everything needed in 28. Of those, the TPL-1 was past the bypass limit in 8. In the rest, the router chose a farther TPL-1 11 times (at most 2.3 min further) and did not 9 times (at least 3.1 min further).
- **Which rule decided:** a hospital with everything needed in 60 cases, the nearest hospital with CT and ICU but missing something in 0, the nearest facility first and then a transfer in 4, and "call 108" in 0. Only the first stop is scored. This set never uses the second rule, so these results say nothing about it. Only unit tests cover it.

Where the router differs:

- **vs Nearest:** differs in 40 of 64 cases. It gains a match in 33 and loses one in 0. In 7 it drives longer for the same match result (2.1 min more on average), and in 0 it gets the same result with no longer drive.
- **vs 2nd in file order:** differs in 54 of 64 cases. It gains a match in 16 and loses one in 4. In 0 it drives longer for the same match result, and in 34 it gets the same result with no longer drive.
- **vs Nearest with CT and ICU:** differs in 30 of 64 cases. It gains a match in 19 and loses one in 2. In 7 it drives longer for the same match result (2.1 min more on average), and in 2 it gets the same result with no longer drive.
- **vs Nearest with what this patient needs:** differs in 15 of 64 cases. It gains a match in 0 and loses one in 4. In 11 it drives longer for the same match result (2.1 min more on average), and in 0 it gets the same result with no longer drive.

Every case where the router and **nearest with what this patient needs** differ. "No match" reflects the capabilities we made up, not the real hospital:

| Scene | Patients | Router | Nearest with what this patient needs |
|---|---|---|---|
| NH48-S6 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Poonamallee, TPL-2, 4.8 min, match |
| NH48-S8 | CHEST | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | ACS Medical College and Hospital, TPL-2, 9.3 min, match |
| NH16-S1 | TBI, TBI+HEMORRHAGE | Community Health Centre, Tangi, PHC, 2.3 min, no match | Manipal Hospital, Bhubaneswar, TPL-2, 45.6 min, match |
| NH16-S1 | HEMORRHAGE, CHEST | Community Health Centre, Tangi, PHC, 2.3 min, no match | Khordha District Government Hospital, TPL-2, 31.6 min, match |
| NH16-S3 | TBI, TBI+HEMORRHAGE | AIIMS Bhubaneswar, TPL-1, 28.6 min, match | Manipal Hospital, Bhubaneswar, TPL-2, 26.6 min, match |
| NH16-S4 | TBI, TBI+HEMORRHAGE | AIIMS Bhubaneswar, TPL-1, 20.2 min, match | Manipal Hospital, Bhubaneswar, TPL-2, 18.1 min, match |
| NH16-S5 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | AIIMS Bhubaneswar, TPL-1, 11.9 min, match | Manipal Hospital, Bhubaneswar, TPL-2, 9.9 min, match |

Capability match by patient type:

| Strategy | TBI | HEMORRHAGE | TBI+HEMORRHAGE | CHEST |
|---|---|---|---|---|
| **Router** | 93.8% | 93.8% | 93.8% | 93.8% |
| Nearest | 25.0% | 50.0% | 25.0% | 68.8% |
| 2nd in file order | 50.0% | 100.0% | 50.0% | 100.0% |
| Nearest with CT and ICU | 43.8% | 81.2% | 43.8% | 100.0% |
| Nearest with what this patient needs | 100.0% | 100.0% | 100.0% | 100.0% |
| Random capable (exact average) | 58.3% | 81.9% | 58.3% | 100.0% |

Every case where the router and **Nearest with CT and ICU** differ:

| Scene | Patients | Router | Nearest with CT and ICU |
|---|---|---|---|
| NH48-S1 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 26.0 min, match | Government Hospital, Kancheepuram, TPL-2, 17.1 min, no match |
| NH48-S6 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Poonamallee, TPL-2, 4.8 min, no match |
| NH48-S6 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Poonamallee, TPL-2, 4.8 min, match |
| NH48-S7 | TBI, TBI+HEMORRHAGE | Sri Ramachandra Medical Centre and Hospital, TPL-1, 7.7 min, match | ACS Medical College and Hospital, TPL-2, 2.1 min, no match |
| NH48-S7 | HEMORRHAGE | Government Hospital, Poonamallee, TPL-2, 4.6 min, match | ACS Medical College and Hospital, TPL-2, 2.1 min, no match |
| NH48-S8 | TBI, HEMORRHAGE, TBI+HEMORRHAGE | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | ACS Medical College and Hospital, TPL-2, 9.3 min, no match |
| NH48-S8 | CHEST | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | ACS Medical College and Hospital, TPL-2, 9.3 min, match |
| NH16-S1 | TBI, TBI+HEMORRHAGE | Community Health Centre, Tangi, PHC, 2.3 min, no match | Khordha District Government Hospital, TPL-2, 31.6 min, no match |
| NH16-S1 | HEMORRHAGE, CHEST | Community Health Centre, Tangi, PHC, 2.3 min, no match | Khordha District Government Hospital, TPL-2, 31.6 min, match |
| NH16-S2 | TBI, TBI+HEMORRHAGE | Manipal Hospital, Bhubaneswar, TPL-2, 34.9 min, match | Khordha District Government Hospital, TPL-2, 20.9 min, no match |
| NH16-S3 | TBI, TBI+HEMORRHAGE | AIIMS Bhubaneswar, TPL-1, 28.6 min, match | Khordha District Government Hospital, TPL-2, 12.5 min, no match |
| NH16-S4 | TBI, TBI+HEMORRHAGE | AIIMS Bhubaneswar, TPL-1, 20.2 min, match | Khordha District Government Hospital, TPL-2, 5.0 min, no match |
| NH16-S5 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | AIIMS Bhubaneswar, TPL-1, 11.9 min, match | Manipal Hospital, Bhubaneswar, TPL-2, 9.9 min, match |
| NH16-S7 | TBI, HEMORRHAGE, TBI+HEMORRHAGE | Apollo Hospitals, Bhubaneswar, TPL-1, 12.2 min, match | Hi-Tech Medical College, Bhubaneswar, TPL-2, 6.9 min, no match |

Every case where the router and **Nearest** differ:

| Scene | Patients | Router | Nearest |
|---|---|---|---|
| NH48-S1 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 26.0 min, match | Government Hospital, Kancheepuram, TPL-2, 17.1 min, no match |
| NH48-S2 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 18.6 min, match | Sriperumbudur Government Hospital, PHC, 10.9 min, no match |
| NH48-S3 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 13.8 min, match | Sriperumbudur Government Hospital, PHC, 6.1 min, no match |
| NH48-S4 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 8.9 min, match | Sriperumbudur Government Hospital, PHC, 4.4 min, no match |
| NH48-S6 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Poonamallee, TPL-2, 4.8 min, no match |
| NH48-S6 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Poonamallee, TPL-2, 4.8 min, match |
| NH48-S7 | TBI, TBI+HEMORRHAGE | Sri Ramachandra Medical Centre and Hospital, TPL-1, 7.7 min, match | ACS Medical College and Hospital, TPL-2, 2.1 min, no match |
| NH48-S7 | HEMORRHAGE | Government Hospital, Poonamallee, TPL-2, 4.6 min, match | ACS Medical College and Hospital, TPL-2, 2.1 min, no match |
| NH48-S8 | TBI, HEMORRHAGE, TBI+HEMORRHAGE | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | ACS Medical College and Hospital, TPL-2, 9.3 min, no match |
| NH48-S8 | CHEST | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | ACS Medical College and Hospital, TPL-2, 9.3 min, match |
| NH16-S2 | TBI, TBI+HEMORRHAGE | Manipal Hospital, Bhubaneswar, TPL-2, 34.9 min, match | Community Health Centre, Tangi, PHC, 16.0 min, no match |
| NH16-S2 | HEMORRHAGE, CHEST | Khordha District Government Hospital, TPL-2, 20.9 min, match | Community Health Centre, Tangi, PHC, 16.0 min, no match |
| NH16-S3 | TBI, TBI+HEMORRHAGE | AIIMS Bhubaneswar, TPL-1, 28.6 min, match | Khordha District Government Hospital, TPL-2, 12.5 min, no match |
| NH16-S4 | TBI, TBI+HEMORRHAGE | AIIMS Bhubaneswar, TPL-1, 20.2 min, match | Khordha District Government Hospital, TPL-2, 5.0 min, no match |
| NH16-S5 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | AIIMS Bhubaneswar, TPL-1, 11.9 min, match | Manipal Hospital, Bhubaneswar, TPL-2, 9.9 min, match |
| NH16-S7 | TBI, HEMORRHAGE, TBI+HEMORRHAGE | Apollo Hospitals, Bhubaneswar, TPL-1, 12.2 min, match | Hi-Tech Medical College, Bhubaneswar, TPL-2, 6.9 min, no match |

Every case where the router and **2nd in file order** differ:

| Scene | Patients | Router | 2nd in file order |
|---|---|---|---|
| NH48-S1 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 26.0 min, match | Government Hospital, Kancheepuram, TPL-2, 17.1 min, no match |
| NH48-S2 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 18.6 min, match | Government Hospital, Kancheepuram, TPL-2, 22.4 min, no match |
| NH48-S2 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 18.6 min, match | Government Hospital, Kancheepuram, TPL-2, 22.4 min, match |
| NH48-S3 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 13.8 min, match | Government Hospital, Kancheepuram, TPL-2, 23.7 min, no match |
| NH48-S3 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 13.8 min, match | Government Hospital, Kancheepuram, TPL-2, 23.7 min, match |
| NH48-S4 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 8.9 min, match | Government Hospital, Kancheepuram, TPL-2, 29.6 min, no match |
| NH48-S4 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 8.9 min, match | Government Hospital, Kancheepuram, TPL-2, 29.6 min, match |
| NH48-S5 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 4.0 min, match | Government Hospital, Kancheepuram, TPL-2, 32.7 min, no match |
| NH48-S5 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 4.0 min, match | Government Hospital, Kancheepuram, TPL-2, 32.7 min, match |
| NH48-S6 | TBI, TBI+HEMORRHAGE | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Kancheepuram, TPL-2, 39.2 min, no match |
| NH48-S6 | HEMORRHAGE, CHEST | Saveetha Medical College Hospital, TPL-1, 7.1 min, match | Government Hospital, Kancheepuram, TPL-2, 39.2 min, match |
| NH48-S7 | TBI, TBI+HEMORRHAGE | Sri Ramachandra Medical Centre and Hospital, TPL-1, 7.7 min, match | Government Hospital, Kancheepuram, TPL-2, 45.7 min, no match |
| NH48-S7 | HEMORRHAGE | Government Hospital, Poonamallee, TPL-2, 4.6 min, match | Government Hospital, Kancheepuram, TPL-2, 45.7 min, match |
| NH48-S7 | CHEST | ACS Medical College and Hospital, TPL-2, 2.1 min, match | Government Hospital, Kancheepuram, TPL-2, 45.7 min, match |
| NH48-S8 | TBI, TBI+HEMORRHAGE | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | Government Hospital, Kancheepuram, TPL-2, 52.0 min, no match |
| NH48-S8 | HEMORRHAGE, CHEST | Sri Ramachandra Medical Centre and Hospital, TPL-1, 11.5 min, match | Government Hospital, Kancheepuram, TPL-2, 52.0 min, match |
| NH16-S1 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | Community Health Centre, Tangi, PHC, 2.3 min, no match | AIIMS Bhubaneswar, TPL-1, 47.6 min, match |
| NH16-S2 | TBI, TBI+HEMORRHAGE | Manipal Hospital, Bhubaneswar, TPL-2, 34.9 min, match | AIIMS Bhubaneswar, TPL-1, 36.9 min, match |
| NH16-S2 | HEMORRHAGE, CHEST | Khordha District Government Hospital, TPL-2, 20.9 min, match | AIIMS Bhubaneswar, TPL-1, 36.9 min, match |
| NH16-S3 | HEMORRHAGE, CHEST | Khordha District Government Hospital, TPL-2, 12.5 min, match | AIIMS Bhubaneswar, TPL-1, 28.6 min, match |
| NH16-S4 | HEMORRHAGE, CHEST | Khordha District Government Hospital, TPL-2, 5.0 min, match | AIIMS Bhubaneswar, TPL-1, 20.2 min, match |
| NH16-S6 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | Apollo Hospitals, Bhubaneswar, TPL-1, 5.8 min, match | AIIMS Bhubaneswar, TPL-1, 10.5 min, match |
| NH16-S7 | TBI, HEMORRHAGE, TBI+HEMORRHAGE | Apollo Hospitals, Bhubaneswar, TPL-1, 12.2 min, match | AIIMS Bhubaneswar, TPL-1, 20.5 min, match |
| NH16-S7 | CHEST | Hi-Tech Medical College, Bhubaneswar, TPL-2, 6.9 min, match | AIIMS Bhubaneswar, TPL-1, 20.5 min, match |
| NH16-S8 | TBI, HEMORRHAGE, TBI+HEMORRHAGE, CHEST | SCB Medical College and Hospital, Cuttack, TPL-1, 10.2 min, match | AIIMS Bhubaneswar, TPL-1, 29.3 min, match |
<!-- metrics:end -->

Reproduce: `python backend/benchmarks/run_eval.py` (seed `2027`; all non-latency
metrics are deterministic).
