# CodeZero — Golden-Hour Emergency Trauma Orchestration Console

> **IIT Madras Road Safety Innovation Challenge & Hackathon (RSIC) 2027**  
> **Card 02: Proof of Concept Submission**

https://github.com/user-attachments/assets/ee572fc9-05c8-444e-90f9-3a2410253d91

**Demo video** (1:56, with voiceover and captions). It uses preset demo data. If the player does not load, [download the MP4](docs/demo/codezero-demo.mp4?raw=true).

---

## 1. Theme and problem

**Theme 03: Emergency Care That Saves Crash Victims**

India faces an acute Golden-Hour emergency response crisis on its National Highways, recording **36.3 deaths per 100 road crashes**. The critical 60-minute window after a severe collision is routinely lost across four disconnected handoff gaps:

1. **Bystander Hesitation:** Citizens witnessing a crash often hesitate to intervene or transport victims due to fear of police interrogation, court summons, and hospital admission deposit demands—despite statutory protection under the Motor Vehicles (Amendment) Act, 2019.
2. **Fatal Secondary Transfers:** Ambulances frequently route victims by raw shortest distance to the nearest Primary Health Centre (PHC) or clinic lacking 24/7 CT scanners, blood banks, or Trauma ICU beds. Critical traumatic brain injury (TBI) and polytrauma patients are then forced into delayed inter-hospital secondary transfers after the Golden Hour has already elapsed.
3. **Cold ER Arrivals:** Receiving trauma bays often learn of a patient's Glasgow Coma Scale (GCS), blood pressure, or hemorrhage severity only when the ambulance reaches the ER gate, delaying CT gantry lock, blood cross-matching, and surgical team mobilization.
4. **Manual Police Paperwork Bottlenecks:** Investigating officers spend a long time (est. ~40 min manual entry, our assumption) manually compiling 18-field iRAD/eDAR digital crash packets from fragmented notes, delaying road clearance and CoERS Sanjaya blackspot correlation.

---

## 2. Solution overview

**CodeZero** is an end-to-end, real-time emergency trauma orchestration platform that unifies all four Golden-Hour stakeholders on a single synchronized state bus:

- **Public & Bystanders (Good Samaritan Intake Receipt + Multilingual Intake):** Issues a timestamped (IST), SHA-256-hashed **Good Samaritan Intake Receipt**. It cites Section 134A, Motor Vehicles Act 1988 (inserted by the 2019 Amendment) for protection from civil and criminal liability, and Rules 168-169, CMVR 1989 (G.S.R. 594(E), 29 Sep 2020) for no compelled disclosure of identity and freedom to leave the hospital without paying or completing admission formalities. It is a timestamped record of voluntary assistance, not a legal instrument, and it stores no name or phone number, while accepting bilingual/multilingual crash caller transcripts (`Tamil`, `Odia`, `Hindi`, `English`).
- **108 Ambulance & Paramedics (TPL Routing + Heavy Rescue + Dual-Mode Highway Triage):** Works out what the patient needs (a CT scan and an open ICU bed, plus neurosurgery or a blood bank for some injuries), rules out hospitals that lack it, and picks the shortest drive among the rest. A small bonus for TPL-1 breaks near ties. If none in range has everything, it picks the nearest with CT and an open ICU bed, names what is missing, and warns to expect a second transfer. If even that is more than 20 minutes (configurable) past the nearest facility, it recommends stabilising at the nearest facility first and then transferring. Not breathing, no pulse or choking always means nearest facility first. If no verified trauma-capable hospital is known, it says so and tells the user to call 108. It requests VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule). TPL levels are our tiers, modelled on CoERS preparedness scoring. Voice intake (`Tamil`/`English`) is paired with **1-Tap Visual Emergency Icons** and a **Speech-Band Clarity Check (`300–3400 Hz`)** that falls back to icons and conservative G-force inference below `35%`.
- **Hospital ER (`/er` wall-board):** Shows separate countdowns to scene arrival and hospital arrival, the triage tier, extracted vitals and a 4-item readiness checklist. "Acknowledge & Lock Trauma Bay" is stored on the server and appears on the dispatch console and the bystander's phone (`/bystander`).
- **Traffic Police & eDAR:** Drafts an 18-field iRAD/eDAR-style packet for an officer to review. Approved drafts are saved locally; CCTNS/iRAD submission is planned. Fields filled from demo data are marked "preset", and outside the two preset corridors the state, police station and blackspot read "Unmapped".

---

## 3. How it works

```
  Crash Telemetry + Audio / Voice Note (POST /api/crash/trigger or /scenario/{key})
         │
         ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                     FastAPI Orchestration Pipeline                      │
  │                                                                         │
  │  1. legal_shield.py   ──► Sec. 134A Intake Receipt (IST + SHA-256)      │
  │  2. voice_triage.py   ──► Dual-Mode Voice / 1-Tap Visual Icons / FB   │
  │  3. tpl_router.py     ──► Patient Needs + Drive Time + Rescue + Alert   │
  │  4. edar_compiler.py  ──► 18-Field iRAD/eDAR + Sanjaya Blackspot Packet │
  └─────────────────────────────────────────────────────────────────────────┘
         │
         ▼  WebSocket Broadcast (/ws, same address as the page)
  ┌──────────────────────────┬──────────────────────────┬──────────────────────────┐
  │ Left Rail + Live Queue   │ Center Decision & Map    │ Right Inspector (340px)  │
  │ SQLite Incidents + Timer │ Leaflet + TPL + Dual-Mode │ ER Prep + 134A + eDAR    │
  └──────────────────────────┴──────────────────────────┴──────────────────────────┘
```

1. **Backend Orchestrator (`backend/app/main.py`, `db.py`, `geo_live.py`):** Accepts custom crash triggers (`POST /api/crash/trigger`), nationwide location searches (`GET /api/geo/search?q=...`), interactive map clicks (enriched via dual-mode **Zero-Key OSM Overpass + Nominatim + OSRM** road-snapped routing or optional **Google Places + Directions** when `GOOGLE_MAPS_API_KEY` is set, with automatic offline fallback), or deterministic demo scenarios (`POST /api/crash/scenario/{scenario_key}`). Persists every incident and lifecycle stage (`TRIAGED` → `AMBULANCE_EN_ROUTE` → `ER_WARM_READY` → `EDAR_SUBMITTED`) in SQLite (`backend/app/data/codezero.db`) and broadcasts ETA and queue updates every 2 seconds over `/ws`. A restart begins with no active incident; earlier ones stay in SQLite.
2. **Dual-Mode Highway Triage (`backend/app/engines/voice_triage.py`):** Pairs bilingual voice intake with always-accessible **1-Tap Visual Emergency Icons** (`Trauma/Bleeding`, `Unconscious`, `Multi-Vehicle`, `Cardiac/Breathing`). If `speech_clarity_ratio < 0.35` (`300–3400 Hz` speech band vs. broadband energy) and no visual icons are tapped yet, noisy voice parsing is suppressed (`extraction_confidence = 0.54`, `fallback_triggered = True`), 1-Tap Visual Icons are recommended, and conservative kinematic G-force inference takes over.
3. **Operations Workbench (`frontend/`):** Built with React 19 + TypeScript + Tailwind CSS v4 + Leaflet (OpenFreeMap dark basemap, with a rough highway outline when offline), featuring a 3-column master-detail layout: Left Navigation Rail + SQLite Live Incident Queue, Center Interactive Corridor Map (with India Location Search Bar, Live Geo Source HUD badge, and road-snapped ambulance polylines) + Explain This Decision panel + Web Audio `AnalyserNode` speech-clarity check (fallback below a 35% speech-band ratio) & SpeechRecognition console, and Right Inspector Panel for ER Warm-Arrival readiness, Good Samaritan Intake Receipt, and eDAR draft approval (saved locally).

---

## 4. Setup and run

### Prerequisites
- **Python 3.11+** (with `venv` or `uv`)
- **Node.js 20+** and `npm`
- **Chrome or Microsoft Edge** (for browser `SpeechRecognition` voice-to-vitals capture)

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\pip install -r requirements.txt
# Linux / macOS:
# ./.venv/bin/pip install -r requirements.txt
```

### 2. Frontend Setup
```bash
cd frontend
npm install
```

### 3. One-Command Launch
- **Windows:**
  ```powershell
  .\run.bat
  ```
- **Linux / macOS:**
  ```bash
  chmod +x run.sh
  ./run.sh
  ```
Open **`http://localhost:5173`** in your browser. The phone view is at `/bystander` and the ER wall-board at `/er`. The page talks only to that address; Vite passes `/api` and `/ws` to the backend on port 8000.

**On several devices:** run `run.bat lan` (or `./run.sh lan`) and open `http://<this PC's Wi-Fi address>:5173/bystander` on a phone on the same network. Windows may ask you to allow Python and Node through the firewall. Phone browsers block the microphone on plain `http`, so use the icons there. There is no login, so use a network you trust.

**Settings (environment variables):**

| Variable | Default | Effect |
|---|---|---|
| `DEMO_OFFLINE` | off | `1` uses preset data only, and the backend makes no network calls. The browser still loads the background map if it has internet, or draws a rough highway outline if not |
| `CODEZERO_HOST` | `127.0.0.1` | `0.0.0.0` accepts other devices |
| `CODEZERO_MAX_BYPASS_MIN` | `20` | Most extra minutes past the nearest facility |
| `CODEZERO_SCENE_ETA_MIN` | `10` | Assumed ambulance-to-scene time |
| `CODEZERO_ALLOWED_ORIGINS` | localhost ports 5173 and 4173 | Other web origins allowed to call the API |
| `CODEZERO_RATE_LIMIT_PER_MIN` | `60` | State-changing requests per client address |

### 4. Reproduce the 3 Built-In Demo Scenarios
Choose one from the Demo Scenarios menu, or trigger via `curl`:
```bash
# 1. NH-48 Two-Wheeler Rollover (TPL-1 Bypass of Sriperumbudur PHC -> Saveetha Apex)
curl -X POST http://localhost:8000/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER

# 2. NH-16 Heavy Truck Entrapment (Odia caller, VEERA-type heavy rescue -> AIIMS Bhubaneswar)
curl -X POST http://localhost:8000/api/crash/scenario/SCENARIO_2_NH16_TRUCK_ENTRAPMENT

# 3. Low Speech-Band Clarity Fallback (Speech Clarity < 35% -> 1-Tap Visual Icons + Kinematic Inference)
curl -X POST http://localhost:8000/api/crash/scenario/SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK
```

### 5. Run the 100-Scenario Synthetic Stress-Test
```bash
# Windows (from repo root):
backend\.venv\Scripts\python.exe backend/benchmarks/run_eval.py

# Linux / macOS (from repo root):
backend/.venv/bin/python backend/benchmarks/run_eval.py
```

After a new run, `npm run build` (or `npm run metrics`) in `frontend/` copies the results into the UI, this README and the docs.

### 6. Tests and acceptance check
```bash
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt   # Linux/macOS: backend/.venv/bin/python
cd backend && .venv/Scripts/python.exe -m pytest -q
bash scripts/acceptance.sh    # from the repo root: fresh clone, install, build, eval, tests, live API checks
```

---

## 5. Data or components

**Glossary:** **CoERS** = Centre of Excellence for Road Safety, IIT Madras · **TPL** = Trauma Care Preparedness Level (TPL-1 apex, TPL-2 district, PHC basic; our tiers, modelled on CoERS preparedness scoring) · **VEERA** = heavy rescue unit (we request VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule)) · **eDAR / iRAD** = electronic Detailed Accident Report / MoRTH integrated road accident database · **ISS** = Injury Severity Score · **GCS** = Glasgow Coma Scale · **MVA 134A** = Section 134A, Motor Vehicles Act 1988 (Good Samaritan protection) · **OSM / OSRM** = OpenStreetMap / Open Source Routing Machine · **PHC** = Primary Health Centre.

- **Hospital Dataset ([`backend/app/data/hospitals_tpl.json`](backend/app/data/hospitals_tpl.json)):** Illustrative demo values, not confirmed by the hospitals. TPL levels are our tiers, modelled on CoERS preparedness scoring (`TPL-1 (Apex Trauma)`, `TPL-2 (District Trauma)`, `PHC / Basic Clinic`) across two high-risk National Highway corridors:
  - `NH-48_CHENNAI`: Sriperumbudur Block PHC, Saveetha Medical College Apex Trauma Centre, Poonamallee District Hospital.
  - `NH-16_ODISHA`: Khordha First-Aid Clinic, AIIMS Bhubaneswar Apex Trauma Wing, Capital Hospital Trauma Unit.
- **Statutory & Regulatory Frameworks:**
  - **Section 134A, Motor Vehicles Act 1988** (inserted by the 2019 Amendment) and **Rules 168-169, CMVR 1989** (G.S.R. 594(E), 29 Sep 2020), cited on the Good Samaritan Intake Receipt.
  - **MoRTH iRAD / eDAR Schema** (18-field digital police crash packet + CoERS Sanjaya blackspot tagging).
- **Software Stack & Live Geo Providers:**
  - **Backend:** Python 3.11, FastAPI, Pydantic v2, Uvicorn, WebSockets, SQLite (`codezero.db`), `httpx` (dual-mode `LIVE_OSM_OVERPASS` + Nominatim + road-snapped OSRM routing, optional `GOOGLE_MAPS_API_KEY` Places/Directions support, `GET /api/geo/search`), NumPy.
  - **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Leaflet with [OpenFreeMap](https://openfreemap.org) tiles (no API key; data © OpenStreetMap contributors), Browser Web Speech API (`SpeechRecognition`) + Web Audio API (`AnalyserNode` 300–3400 Hz speech-band clarity check) + 1-Tap Visual Emergency Icons.

---

## 6. Results

The routing, triage and eDAR rules are deterministic and give a reason for every decision. The headline metric, **rule-conformance**, is a synthetic, partly circular check, not clinical evidence: it shows the router follows its own CT/ICU rule. A second test uses real hospital locations and compares the router with simple strategies. Everything in the tables below is generated from [`eval_results.json`](backend/benchmarks/eval_results.json). Every assumption is listed in [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md).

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

The other differences are listed in [`docs/FAILURE_MODES.md`](docs/FAILURE_MODES.md).
<!-- metrics:end -->

### Where It Fails (Honest Failure Analysis — CoERS Rule #02)
Full engineering analysis is documented in [`docs/FAILURE_MODES.md`](docs/FAILURE_MODES.md). Key known limitations and failure modes:

1. **Voice Degradation in Loud Highway Environments:** Monsoon rain and highway traffic degrade browser speech recognition; CodeZero therefore pairs voice intake with always-accessible **1-Tap Visual Emergency Icons** and a lightweight `300–3400 Hz` speech-band energy ratio check (`< 35%` clarity threshold, currently a design constant rather than a field-calibrated WER curve) rather than relying on uncalibrated microphone SPL readings.
2. **Minor Injuries Still Skip Nearby Clinics:** Every patient is sent to a hospital with CT and an open ICU bed, even when a clinic could treat them. At scale this would crowd larger ERs. The limits of the needs rule are in `docs/FAILURE_MODES.md` §5.
3. **Missed Entrapment:** A rescue unit is requested only for heavy trucks or when someone reports entrapment. A car occupant who is trapped but not reported as trapped would be missed.
4. **Static Hospital Telemetry (No Live HL7 / Heartbeat Integration Yet):** `hospitals_tpl.json` is static; its capability and ICU values are illustrative, not supplied by the hospitals. Hospitals found on the live map have unknown capabilities, so outside the two preset areas the answer is always "call 108".
5. **Rural 2G / Cellular Dead Zones & Phone Sensor False Positives:** Live WebSocket streaming drops in dead zones (a 140-byte store-and-forward SMS/USSD fallback is designed in `docs/FAILURE_MODES.md` but not yet implemented), and single-axis smartphone accelerometer spikes (potholes/phone drops) require multi-sensor confirmation + 10s cancellation before production deployment.

---

## 7. Demo and pitch links

- **Idea Submission PDF (Card 01):** `[Insert Google Drive Link — Public View Access]`
- **Pitch Deck PDF (Card 04):** `[Insert Google Drive Link — Public View Access]`
- **Demo Video MP4 (Card 03, 1:56, 1920x1080, 30 fps):** [watch](https://github.com/user-attachments/assets/ee572fc9-05c8-444e-90f9-3a2410253d91) or [download](docs/demo/codezero-demo.mp4?raw=true)
- **Code Repository ZIP (Card 02):** `[Insert Google Drive Link — Public View Access]`

---

## 8. Team

**Solo Submission**
- **Avaneesh Subramaniam** — B.E Computer Science & Engineering (3rd Year), **Chennai Institute of Technology (CIT), Chennai**  
  *Role:* End-to-end system architecture, FastAPI & WebSocket orchestration, Legal Shield / Voice Triage / TPL Routing / eDAR engines, 100-Scenario Synthetic Stress-Test (run_eval.py), failure-mode analysis, and 4-quadrant React command console.
