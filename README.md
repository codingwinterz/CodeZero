# CodeZero — Golden-Hour Emergency Trauma Orchestration Console

> **IIT Madras Road Safety Innovation Challenge & Hackathon (RSIC) 2027**  
> **Card 02: Proof of Concept Submission**

---

## 1. Theme and problem

**Theme 03: Emergency Care That Saves Crash Victims**

India faces an acute Golden-Hour emergency response crisis on its National Highways, recording **36.3 deaths per 100 road crashes**. The critical 60-minute window after a severe collision is routinely lost across four disconnected handoff gaps:

1. **Bystander Hesitation:** Citizens witnessing a crash often hesitate to intervene or transport victims due to fear of police interrogation, court summons, and hospital admission deposit demands—despite statutory protection under the Motor Vehicles (Amendment) Act, 2019.
2. **Fatal Secondary Transfers:** Ambulances frequently route victims by raw shortest distance to the nearest Primary Health Centre (PHC) or clinic lacking 24/7 CT scanners, blood banks, or Trauma ICU beds. Critical traumatic brain injury (TBI) and polytrauma patients are then forced into delayed inter-hospital secondary transfers after the Golden Hour has already elapsed.
3. **Cold ER Arrivals:** Receiving trauma bays often learn of a patient's Glasgow Coma Scale (GCS), blood pressure, or hemorrhage severity only when the ambulance reaches the ER gate, delaying CT gantry lock, blood cross-matching, and surgical team mobilization.
4. **Manual Police Paperwork Bottlenecks:** Investigating officers spend an estimated **~40 minutes per crash** manually compiling 18-field iRAD/eDAR digital crash packets from fragmented notes, delaying road clearance and CoERS Sanjaya blackspot correlation.

---

## 2. Solution overview

**CodeZero** is an end-to-end, real-time emergency trauma orchestration platform that unifies all four Golden-Hour stakeholders on a single synchronized state bus:

- **Public & Bystanders (Good Samaritan Intake Receipt + Multilingual Intake):** Automatically issues a timestamped (IST), SHA-256 tamper-evident **Good Samaritan Intake Receipt — citing statutory protection under Section 134A of the Motor Vehicles Act, 1988 (as amended in 2019) & MoRTH Good Samaritan Rules, 2020** (timestamped proof of voluntary emergency assistance; no compulsory disclosure or hospital detention), while accepting bilingual/multilingual crash caller transcripts (`Tamil`, `Odia`, `Hindi`, `English`).
- **108 Ambulance & Paramedics (CoERS TPL Routing + VEERA Extrication + Dual-Mode Highway Triage):** Scores corridor hospitals using ETA combined with CoERS Trauma Care Preparedness Level (`TPL-1`, `TPL-2`, `PHC`) capabilities—explicitly rejecting facilities without 24/7 CT or open ICU beds for `CRITICAL` trauma. Automatically flags **VEERA heavy-extrication dispatch** for `Heavy-Truck-Collision` or `peak_g_force >= 8.0`, and provides **Dual-Mode Highway Triage**: primary bilingual voice intake (`Tamil`/`English`) paired with always-accessible **1-Tap Visual Emergency Icons** (`Trauma/Bleeding`, `Unconscious`, `Multi-Vehicle`, `Cardiac/Breathing`) plus a lightweight Web Audio **Speech-Band Clarity Check (`300–3400 Hz`)** that recommends 1-Tap Visual Icons and falls back to kinematic G-force inference when speech clarity drops below `35%`.
- **Hospital ER ("Warm-Arrival" Board):** Streams a live ETA countdown, `CRITICAL (ISS > 15)` trauma tier alert, extracted vitals (`GCS`, `Age/Sex`, `BP`, `Bleeding`, `Suspected Injuries`), and a 4-item department readiness checklist (`Radiology & Trauma Bay`, `Blood Bank`, `Surgical Trauma`, `Emergency Triage`).
- **Traffic Police & CoERS Sanjaya / eDAR:** Auto-populates all **18 core iRAD/eDAR fields** with GPS pin, highway geometry context, impact telemetry, Good Samaritan receipt reference, and `sanjaya_blackspot_flag = True` (**~40 min est. manual entry saved** — engineering assumption: 18/18 iRAD/eDAR fields auto-populated from live dispatch).

---

## 3. How it works

```
  Crash Telemetry + Audio / Voice Note (POST /api/crash/trigger or /scenario/{key})
         │
         ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                     FastAPI Orchestration Pipeline                      │
  │                                                                         │
  │  1. legal_shield.py   ──► MVA 2019 Sec. 134A Pass (IST + SHA-256)       │
  │  2. voice_triage.py   ──► Dual-Mode Voice / 1-Tap Visual Icons / FB   │
  │  3. tpl_router.py     ──► CoERS TPL Scoring + VEERA + 4-Item ER Alert   │
  │  4. edar_compiler.py  ──► 18-Field iRAD/eDAR + Sanjaya Blackspot Packet │
  └─────────────────────────────────────────────────────────────────────────┘
         │
         ▼  WebSocket Broadcast (ws://localhost:8000/ws)
  ┌──────────────────────────┬──────────────────────────┬──────────────────────────┐
  │ Left Rail + Live Queue   │ Center Decision & Map    │ Right Inspector (340px)  │
  │ SQLite Incidents + Timer │ Leaflet + TPL + Dual-Mode │ ER Prep + 134A + eDAR    │
  └──────────────────────────┴──────────────────────────┴──────────────────────────┘
```

1. **Backend Orchestrator (`backend/app/main.py`, `db.py`, `geo_live.py`):** Accepts custom crash triggers (`POST /api/crash/trigger`), nationwide location searches (`GET /api/geo/search?q=...`), interactive map clicks (enriched via dual-mode **Zero-Key OSM Overpass + Nominatim + OSRM** road-snapped routing or optional **Google Places + Directions** when `GOOGLE_MAPS_API_KEY` is set, with automatic offline fallback), or deterministic demo scenarios (`POST /api/crash/scenario/{scenario_key}`). Persists every incident and lifecycle stage (`TRIAGED` → `AMBULANCE_EN_ROUTE` → `ER_WARM_READY` → `EDAR_SUBMITTED`) in SQLite (`backend/app/data/codezero.db`) and broadcasts 2-second WebSocket heartbeats (hospital ICU pings, ETA countdown ticks, and live queue updates) over `/ws`.
2. **Dual-Mode Highway Triage (`backend/app/engines/voice_triage.py`):** Pairs bilingual voice intake with always-accessible **1-Tap Visual Emergency Icons** (`Trauma/Bleeding`, `Unconscious`, `Multi-Vehicle`, `Cardiac/Breathing`). If `speech_clarity_ratio < 0.35` (`300–3400 Hz` speech band vs. broadband energy) and no visual icons are tapped yet, noisy voice parsing is suppressed (`extraction_confidence = 0.54`, `fallback_triggered = True`), 1-Tap Visual Icons are recommended, and conservative kinematic G-force inference takes over.
3. **DisputeDesk-Style Operations Workbench (`frontend/`):** Built with React 19 + TypeScript + Tailwind CSS v4 + Leaflet (Esri World Dark Gray Base + Reference labels), featuring a 3-column master-detail layout: Left Navigation Rail + SQLite Live Incident Queue, Center Interactive Corridor Map (with India Location Search Bar, Live Geo Source HUD badge, and road-snapped ambulance polylines) + TPL Hospital Scoring Table + Live Web Audio API `AnalyserNode` Decibel Meter & SpeechRecognition console, and Right Inspector Panel for ER Warm-Arrival readiness, MV Act Sec 134A Pass, and 1-click eDAR filing.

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
Open **`http://localhost:5173`** in your browser. (Backend API runs at `http://localhost:8000` and WebSocket at `ws://localhost:8000/ws`.)

### 4. Reproduce the 3 Built-In Demo Scenarios
Click the scenario buttons in the top command bar, or trigger via `curl`:
```bash
# 1. NH-48 Two-Wheeler Rollover (TPL-1 Bypass of Sriperumbudur PHC -> Saveetha Apex)
curl -X POST http://localhost:8000/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER

# 2. NH-16 Heavy Truck Entrapment (9.1G, Odia caller, VEERA Extrication -> AIIMS Bhubaneswar)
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

---

## 5. Data or components

**Glossary:** **CoERS** = Centre of Excellence for Road Safety, IIT Madras · **TPL** = Trauma Care Preparedness Level (TPL-1 apex, TPL-2 district, PHC basic) · **VEERA** = heavy-vehicle hydraulic extrication / rescue unit · **eDAR / iRAD** = electronic Detailed Accident Report / MoRTH integrated road accident database · **ISS** = Injury Severity Score · **GCS** = Glasgow Coma Scale · **MVA 134A** = Motor Vehicles (Amendment) Act 2019, Section 134A (Good Samaritan protection) · **OSM / OSRM** = OpenStreetMap / Open Source Routing Machine · **PHC** = Primary Health Centre.

- **Hospital Dataset ([`backend/app/data/hospitals_tpl.json`](backend/app/data/hospitals_tpl.json)):** Modeled on CoERS **Trauma Care Preparedness Level (`TPL`)** tiers (`TPL-1 (Apex Trauma)`, `TPL-2 (District Trauma)`, `PHC / Basic Clinic`) across two high-risk National Highway corridors:
  - `NH-48_CHENNAI`: Sriperumbudur Block PHC, Saveetha Medical College Apex Trauma Centre, Poonamallee District Hospital.
  - `NH-16_ODISHA`: Khordha First-Aid Clinic, AIIMS Bhubaneswar Apex Trauma Wing, Capital Hospital Trauma Unit.
- **Statutory & Regulatory Frameworks:**
  - **Section 134A of the Motor Vehicles Act, 1988 (as amended in 2019) & MoRTH Good Samaritan Rules, 2020** (cited on the timestamped Good Samaritan Intake Receipt as proof of voluntary emergency assistance — no compulsory disclosure or hospital detention).
  - **MoRTH iRAD / eDAR Schema** (18-field digital police crash packet + CoERS Sanjaya blackspot tagging).
- **Software Stack & Live Geo Providers:**
  - **Backend:** Python 3.11, FastAPI, Pydantic v2, Uvicorn, WebSockets, SQLite (`codezero.db`), `httpx` (dual-mode `LIVE_OSM_OVERPASS` + Nominatim + road-snapped OSRM routing, optional `GOOGLE_MAPS_API_KEY` Places/Directions support, `GET /api/geo/search`), NumPy.
  - **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Leaflet (Esri World Dark Gray tiles), Browser Web Speech API (`SpeechRecognition`) + Web Audio API (`AnalyserNode` 300–3400 Hz speech-band clarity check) + 1-Tap Visual Emergency Icons.

---

## 6. Results

**Headline Outcome — Capability-Matched Apex Trauma Routing & Secondary-Transfer Avoidance:** Across the **100-Scenario Synthetic Stress-Test** ([`backend/benchmarks/run_eval.py`](backend/benchmarks/run_eval.py), `seed=2027`, [`eval_results.json`](backend/benchmarks/eval_results.json)), CodeZero achieved **100.0% (75/75 simulated critical cases) simulated secondary-transfer avoidance**, bypassing every non-CT / zero-ICU clinic in favor of capability-matched Apex Trauma centres. Deterministic in-process rule evaluation averaged **0.68 ms** (`0.682 ms` mean). *Deterministic auditable rules govern safety-critical hospital routing and eDAR generation, while bilingual speech-to-text and 1-Tap Visual Emergency Icons operate at the Dual-Mode Highway Triage intake layer.* (These are simulated inputs, not field outcomes; live map routing uses real OSM Overpass + OSRM.)

| Metric | Measured Result | Notes |
|---|---|---|
| Simulated transfer avoidance (`CRITICAL` trauma) | **100.0% (75/75 simulated critical cases)** | Every simulated critical case bypassed non-CT / 0-ICU clinics |
| Under-triage rate (Cohorts B/C/D not tagged `CRITICAL`) | **0.0% (0/75)** | Zero critical cases downgraded |
| Deterministic in-process rule evaluation time | **0.682 ms** mean · **0.668 ms** p50 · **0.821 ms** p95 · **0.938 ms** max | 4 Python engines in-process (excludes ASR & network I/O) |
| Total simulated incidents evaluated | **100** | 25 each across Cohorts A, B, C, D |
| VEERA heavy-entrapment extrication trigger | **93.0%** accuracy (**100.0%** sensitivity `25/25`, **90.7%** specificity `68/75`) | `100.0%` rule conformance (`truck OR >= 8.0G`) |
| Speech-Band Clarity Fallback (`< 35%`, Cohort D) | **100.0% (25/25)** fallback triggered · **0.0% (0/75)** false fallbacks (Cohorts A–C) | Recommends 1-Tap Visual Icons; confidence pinned at `0.54` |
| iRAD / eDAR auto-compilation | **1800/1800** fields populated (**100/100** full 18/18 packets) | **~40 min est. manual entry saved/crash** (engineering assumption: 18/18 iRAD/eDAR fields auto-populated from live dispatch) |

### Where It Fails (Honest Failure Analysis — CoERS Rule #02)
Full engineering analysis is documented in [`docs/FAILURE_MODES.md`](docs/FAILURE_MODES.md). Key known limitations and failure modes:

1. **Voice Degradation in Loud Highway Environments:** Monsoon rain and highway traffic degrade browser speech recognition; CodeZero therefore pairs voice intake with always-accessible **1-Tap Visual Emergency Icons** and a lightweight `300–3400 Hz` speech-band energy ratio check (`< 35%` clarity threshold, currently a design constant rather than a field-calibrated WER curve) rather than relying on uncalibrated microphone SPL readings.
2. **Over-Routing of Minor Injuries to TPL-1 Apex Centres:** In Cohort A, **25/25 non-critical crashes** were routed to TPL-1 apex hospitals because capability weighting outweighs ETA even for moderate injuries—risking apex ER congestion at scale.
3. **Precautionary Extrication Over-Dispatch:** `7/75` non-truck crashes (`>= 8.0G` two-wheelers and cars) triggered hydraulic extrication dispatch (`90.7%` specificity), which can tie up rescue units.
4. **Static Hospital Telemetry (No Live HL7 / Heartbeat Integration Yet):** `hospitals_tpl.json` is static; there is no live hospital CT/ICU heartbeat TTL yet (if a CT scanner goes offline 10 minutes prior, the router does not yet auto-downgrade the facility).
5. **Rural 2G / Cellular Dead Zones & Phone Sensor False Positives:** Live WebSocket streaming drops in dead zones (a 140-byte store-and-forward SMS/USSD fallback is designed in `docs/FAILURE_MODES.md` but not yet implemented), and single-axis smartphone accelerometer spikes (potholes/phone drops) require multi-sensor confirmation + 10s cancellation before production deployment.

---

## 7. Demo and pitch links

- **Idea Submission PDF (Card 01):** `[Insert Google Drive Link — Public View Access]`
- **Pitch Deck PDF (Card 04):** `[Insert Google Drive Link — Public View Access]`
- **Demo Video MP4 (Card 03 — `76.50 s` / `1:16.50`, `1920x1080`, `30 fps`, `15.27 MB`):** `[Insert Google Drive Link — Public View Access]`
- **Code Repository ZIP (Card 02):** `[Insert Google Drive Link — Public View Access]`

---

## 8. Team

**Solo Submission**
- **Avaneesh Subramaniam** — B.Tech in Artificial Intelligence & Data Science (3rd Year), **Chennai Institute of Technology (CIT), Chennai**  
  *Role:* End-to-end system architecture, FastAPI & WebSocket orchestration, Legal Shield / Voice Triage / CoERS TPL Routing / eDAR engines, 100-Scenario Synthetic Stress-Test (run_eval.py), failure-mode analysis, and 4-quadrant React command console.
