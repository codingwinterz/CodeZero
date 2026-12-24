"""
Generate IIT Madras RSIC 2027 submission documents:
  1. submission_assets/generated/CodeZero_Idea_Submission.docx  (Card 01)
  2. submission_assets/generated/CodeZero_Pitch_Deck.pptx       (Card 04, 10 slides)

Metrics come from backend/benchmarks/eval_results.json. Output goes to generated/ so the
hand-edited files next to this script are never overwritten.

Run with:
  backend/.venv/Scripts/python.exe submission_assets/generate_docs.py
"""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches as PptIn
from pptx.util import Pt as PptPt

OUT_DIR = Path(__file__).resolve().parent / "generated"
DOCX_PATH = OUT_DIR / "CodeZero_Idea_Submission.docx"
PPTX_PATH = OUT_DIR / "CodeZero_Pitch_Deck.pptx"

_EVAL = Path(__file__).resolve().parents[1] / "backend" / "benchmarks" / "eval_results.json"
_S = json.loads(_EVAL.read_text(encoding="utf-8"))["summary"]
_LAT, _CONF, _TRIAGE = _S["latency_end_to_end"], _S["rule_conformance"], _S["triage_fidelity"]
_EXT, _CLARITY = _S["extrication"], _S["speech_clarity_fallback"]
CONF_TEXT = f"{_CONF['rate_pct']}% ({_CONF['conforming']}/{_CONF['critical_incidents']} simulated critical cases)"
_BASE = _CONF["strategies"]
BASELINE_TEXT = (
    f"Baselines: nearest facility {_BASE['nearest']['rate_pct']}%, 2nd in file order "
    f"{_BASE['second_in_file_order']['rate_pct']}%, nearest with CT and ICU {_BASE['nearest_with_ct_and_icu']['rate_pct']}%."
)
MANUAL_MIN = _S["edar"]["assumed_manual_entry_min"]


# =========================================================================== #
# Part 1: DOCX — Card 01 Idea Submission (8 Mandatory Sections)
# =========================================================================== #
DOC_NAVY = RGBColor(0x0F, 0x17, 0x2A)
DOC_SLATE = RGBColor(0x33, 0x41, 0x55)
DOC_MUTED = RGBColor(0x64, 0x74, 0x8B)
DOC_ROSE = RGBColor(0xBE, 0x12, 0x3C)
DOC_EMERALD = RGBColor(0x04, 0x78, 0x57)


def _shade_cell(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=90, bottom=90, left=130, right=130) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _add_heading_1(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="CBD5E1"/></w:pBdr>'
    )
    pPr.append(pBdr)
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(13.5)
    run.font.color.rgb = DOC_NAVY


def _add_body(doc: Document, text: str, bold_prefix: str | None = None) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.name = "Calibri"
        r0.font.size = Pt(10.5)
        r0.font.color.rgb = DOC_NAVY
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    r.font.color.rgb = DOC_SLATE


def _add_bullet(doc: Document, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.12
    r0 = p.add_run(bold_prefix)
    r0.bold = True
    r0.font.name = "Calibri"
    r0.font.size = Pt(10.2)
    r0.font.color.rgb = DOC_NAVY
    r1 = p.add_run(text)
    r1.font.name = "Calibri"
    r1.font.size = Pt(10.2)
    r1.font.color.rgb = DOC_SLATE


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]], col_widths: list[float]) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"

    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].width = Inches(col_widths[i])
        _shade_cell(hdr_cells[i], "0F172A")
        _set_cell_margins(hdr_cells[i])
        p = hdr_cells[i].paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for r_idx, row in enumerate(rows):
        cells = table.rows[r_idx + 1].cells
        bg = "F8FAFC" if r_idx % 2 == 0 else "FFFFFF"
        for c_idx, val in enumerate(row):
            cells[c_idx].width = Inches(col_widths[c_idx])
            _shade_cell(cells[c_idx], bg)
            _set_cell_margins(cells[c_idx])
            p = cells[c_idx].paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(val)
            r.bold = c_idx == 0
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.color.rgb = DOC_NAVY if c_idx == 0 else DOC_SLATE


def build_docx() -> None:
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)
        # Footer
        fp = section.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fr = fp.add_run("CodeZero · IIT Madras RSIC 2027 (Card 01 — Idea Submission) · Avaneesh Subramaniam (CIT Chennai)")
        fr.font.name = "Calibri"
        fr.font.size = Pt(8.5)
        fr.font.color.rgb = DOC_MUTED

    # Title Banner Table
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    bcell = banner.rows[0].cells[0]
    bcell.width = Inches(7.0)
    _shade_cell(bcell, "0F172A")
    _set_cell_margins(bcell, top=160, bottom=160, left=200, right=200)
    bp1 = bcell.paragraphs[0]
    bp1.paragraph_format.space_after = Pt(2)
    br1 = bp1.add_run("CODEZERO — AUTONOMOUS GOLDEN-HOUR CRASH ORCHESTRATION")
    br1.bold = True
    br1.font.name = "Calibri"
    br1.font.size = Pt(16)
    br1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    bp2 = bcell.add_paragraph()
    bp2.paragraph_format.space_after = Pt(2)
    br2 = bp2.add_run("IIT Madras Road Safety Innovation Challenge & Hackathon (RSIC) 2027  |  Card 01: Idea Submission")
    br2.bold = True
    br2.font.name = "Calibri"
    br2.font.size = Pt(10.5)
    br2.font.color.rgb = RGBColor(0x38, 0xBD, 0xF8)

    bp3 = bcell.add_paragraph()
    bp3.paragraph_format.space_after = Pt(0)
    br3 = bp3.add_run("Submitted by: Avaneesh Subramaniam · 3rd Year B.E Computer Science & Engineering, Chennai Institute of Technology (CIT)")
    br3.font.name = "Calibri"
    br3.font.size = Pt(9.5)
    br3.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    # Glossary (no unexplained acronyms)
    _add_body(
        doc,
        "CoERS = Centre of Excellence for Road Safety, IIT Madras; TPL = Trauma Care Preparedness Level (our tiers, modelled on CoERS preparedness scoring); "
        "VEERA = heavy rescue unit (we request VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule)); eDAR / iRAD = electronic Detailed Accident Report / "
        "MoRTH integrated road accident database; ISS = Injury Severity Score; GCS = Glasgow Coma Scale; "
        "MVA 134A = Section 134A, Motor Vehicles Act 1988 (Good Samaritan protection); "
        "OSM / OSRM = OpenStreetMap / Open Source Routing Machine; PHC = Primary Health Centre.",
        bold_prefix="Glossary: ",
    )

    # 1. Theme
    _add_heading_1(doc, "1. Theme")
    _add_body(
        doc,
        "Theme 03: Emergency Care That Saves Crash Victims (IIT Madras Road Safety Innovation Challenge & Hackathon 2027). "
        "CodeZero targets the critical post-crash Golden Hour (first 60 minutes) by reducing legal hesitation, "
        "preventable secondary hospital transfers, cold ER arrivals, and manual police crash documentation.",
    )

    # 2. Problem Definition
    _add_heading_1(doc, "2. Problem Definition")
    _add_body(
        doc,
        "India recorded 36.3 deaths per 100 road accidents in 2024 and 36.7 in 2025 (MoRTH, Road Accidents in India). Even when a crash is "
        "survived on impact, the Golden Hour is routinely lost across four uncoordinated handoff failures:",
    )
    _add_bullet(
        doc,
        "Bystander Hesitation & Legal Fear: ",
        "Passing citizens delay calling 108 or transporting victims due to fear of police detention, repeated court "
        "summons, and hospital admission deposit demands—despite protection under Section 134A, Motor Vehicles Act 1988.",
    )
    _add_bullet(
        doc,
        "Fatal Secondary Inter-Hospital Transfers: ",
        "Ambulances frequently route victims by raw shortest distance to nearby Primary Health Centres (PHCs) or basic "
        "clinics lacking 24/7 CT scanners, blood banks, or Trauma ICU beds. Critical TBI/polytrauma patients must then "
        "undergo delayed secondary transfers after the Golden Hour has expired.",
    )
    _add_bullet(
        doc,
        "Cold Trauma Bay Arrivals: ",
        "Receiving Emergency Rooms learn of patient vitals (GCS, BP, suspected hemorrhage) only upon ambulance arrival, "
        "delaying CT gantry lock, blood cross-matching, and neurosurgical/orthopedic team activation.",
    )
    _add_bullet(
        doc,
        f"Manual Police Crash Paperwork (est. ~{MANUAL_MIN} min manual entry, assumption): ",
        "Highway traffic constables spend time on every incident manually compiling 18-field iRAD/eDAR digital crash "
        "packets, delaying highway clearance and CoERS Sanjaya blackspot correlation.",
    )

    # 3. Road Users and Place
    _add_heading_1(doc, "3. Road Users and Place")
    _add_styled_table(
        doc,
        ["Dimension", "Target Scope"],
        [
            [
                "Vulnerable Road Users",
                "Two-wheeler riders (high ejection & TBI risk), heavy commercial truck drivers (cabin entrapment risk), "
                "and passing Good Samaritan citizens rendering first aid on high-speed corridors.",
            ],
            [
                "Institutional Responders",
                "108 EMS ambulance paramedics, heavy rescue units (VEERA-type), Trauma Care Preparedness Level "
                "(TPL-1/TPL-2) ER teams, and State Traffic Police / District Road Safety Committees (DRSC).",
            ],
            [
                "Pilot Highway Corridors",
                "NH-48 Chennai–Bengaluru Freight Corridor (Sriperumbudur blackspot zone; Tamil) and NH-16 East Coast "
                "Corridor, Odisha (Khordha Bypass blackspot zone; Odia), scalable nationwide.",
            ],
        ],
        [1.8, 5.2],
    )

    # 4. Proposed Solution
    _add_heading_1(doc, "4. Proposed Solution")
    _add_body(
        doc,
        "CodeZero is a software-only, WebSocket-synchronized Golden-Hour operations workbench backed by SQLite persistence "
        "and nationwide live hospital discovery (LIVE_OSM_OVERPASS + road-snapped OSRM polylines, optional GOOGLE_MAPS_API_KEY, "
        "and GET /api/geo/search) that turns a crash event into simultaneous action packets:",
    )
    _add_bullet(
        doc,
        "Q1 — Public & Bystander Shield (legal_shield.py): ",
        "Issues an instant IST-timestamped, SHA-256-hashed Good Samaritan Intake Receipt citing Section 134A, Motor Vehicles "
        "Act 1988 and Rules 168-169, CMVR 1989 (G.S.R. 594(E), 29 Sep 2020). It is a record of voluntary assistance, not a legal "
        "instrument, and stores no name or phone number. It is paired with bilingual/multilingual intake.",
    )
    _add_bullet(
        doc,
        "Q2 — 108 Ambulance, TPL Routing & Voice-to-Vitals (voice_triage.py + tpl_router.py): ",
        "Extracts structured clinical vitals (GCS, Age/Sex, BP, Bleeding, ISS Risk Tier) from hands-free speech dictation "
        "and works out what the patient needs (CT, open ICU bed, neurosurgery, blood bank), rules out hospitals that lack it, "
        "and picks the shortest drive among the rest. If none in range has it all, it uses the nearest with CT and ICU and flags the gap. Requests VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule).",
    )
    _add_bullet(
        doc,
        "Q3 — Hospital ER 'Warm-Arrival' Board: ",
        "Streams live ETA countdowns, CRITICAL (ISS > 15) alerts, and a 4-item department readiness checklist (Trauma Bay "
        "& CT, Massive Transfusion Blood Bank prep, Specialty Surgery activation, and Airway/ATLS handoff).",
    )
    _add_bullet(
        doc,
        "Q4 — Traffic Police & CoERS Sanjaya / eDAR (edar_compiler.py): ",
        "Drafts 18 iRAD/eDAR-style fields with GPS pin, highway geometry context, impact telemetry, Good "
        "Samaritan receipt reference, and a preset blackspot ID in the demo corridors, ready for an officer to approve. Saved locally; CCTNS/iRAD submission is planned.",
    )

    # 5. Novelty
    _add_heading_1(doc, "5. Novelty")
    _add_bullet(
        doc,
        "Patient-Needs Routing: ",
        "Replaces blind distance-based dispatch with a check of what this patient needs, then drive time, and "
        "a stated reason for every hospital that is ruled out.",
    )
    _add_bullet(
        doc,
        "Dual-Mode Highway Triage (Voice + 1-Tap Visual Emergency Icons): ",
        "Instead of relying on uncalibrated microphone dB claims or unguarded ASR in loud highway rain and traffic, CodeZero "
        "pairs primary voice triage with always-accessible 1-Tap Visual Emergency Icons (Trauma/Bleeding, Unconscious, "
        "Multi-Vehicle, Cardiac/Breathing) and a lightweight Web Audio 300–3400 Hz speech-band clarity check (< 35% triggers "
        "1-Tap Visual suggestion and conservative kinematic G-force fallback).",
    )
    _add_bullet(
        doc,
        "Good Samaritan Intake Receipt: ",
        "Gives the helper a timestamped, SHA-256-hashed record citing Section 134A, Motor Vehicles Act 1988 and "
        "Rules 168-169, CMVR 1989. It is not a legal instrument.",
    )
    _add_bullet(
        doc,
        "Single-Event 4-Sector WebSocket Synchronization: ",
        "Unifies Citizen, 108 Paramedic, Hospital ER, and Traffic Police on one shared state bus with zero duplicate data entry.",
    )

    # 6. Road Safety Impact
    _add_heading_1(doc, "6. Road Safety Impact")
    _add_styled_table(
        doc,
        ["Target Outcome", "Baseline Problem", "CodeZero Mechanism & Measurable KPI"],
        [
            [
                "Fewer Secondary Transfers",
                "Critical TBI victims routed to no-CT/0-ICU PHCs",
                f"Rule-conformance {CONF_TEXT}. Synthetic check, not clinical evidence",
            ],
            [
                "Compress Door-to-CT Time",
                "Cold ER arrivals delay CT and blood prep",
                "4-item ER checklist sent while the ambulance is on its way",
            ],
            [
                "Protect Bystanders (Sec 134A)",
                "Citizen hesitation from legal/hospital harassment fear",
                "SHA-256-hashed intake receipt citing Section 134A, issued on every crash trigger",
            ],
            [
                "Reduce Police Manual Entry",
                f"est. ~{MANUAL_MIN} min manual entry per crash (assumption)",
                "An 18-field draft for an officer to check, with preset fields marked. Time saved has not been measured",
            ],
        ],
        [1.8, 2.3, 2.9],
    )

    # 7. Evidence
    _add_heading_1(doc, "7. Evidence (Working PoC & Honest Failure Analysis)")
    _add_body(
        doc,
        f"Rule-conformance: {CONF_TEXT} in the reproducible 100-scenario synthetic test (backend/benchmarks/run_eval.py, "
        f"seed=2027). This is a synthetic, partly circular check, not clinical evidence. {BASELINE_TEXT} "
        "Deterministic auditable rules govern safety-critical hospital routing and eDAR generation, while "
        "speech-to-text AI operates at the bilingual voice intake layer.",
    )
    _add_bullet(doc, "Rule-Conformance: ", f"{CONF_TEXT}; {_TRIAGE['under_triage_rate_pct']}% under-triage on phrases the rules know. {BASELINE_TEXT} The test cannot show the router is better than the last two.")
    _add_bullet(doc, "Deterministic Rule Evaluation Time: ", f"{_LAT['mean_ms']:.2f} ms mean ({_LAT['p95_ms']:.2f} ms p95, {_LAT['max_ms']:.2f} ms max) across all 4 engines in-process.")
    _add_bullet(doc, "Heavy Rescue Trigger: ", f"{_EXT['sensitivity_pct']}% sensitivity, {_EXT['specificity_pct']}% specificity. Circular: label and rule are both heavy truck.")
    _add_bullet(doc, "Speech-Band Clarity Fallback (< 35%): ", f"{_CLARITY['cohort_d_fallback_rate_pct']}% fallback activation in Cohort D (low 300–3400 Hz speech clarity) with {_CLARITY['cohorts_abc_false_fallback_rate_pct']}% false fallbacks in Cohorts A–C, prompting 1-Tap Visual Emergency Icons.")
    _add_bullet(
        doc,
        "Honest Limitations (CoERS Rule #02, docs/FAILURE_MODES.md): ",
        "Current eval uses synthetic transcripts and a static 6-hospital JSON without live HL7/CT heartbeats; "
        f"{_TRIAGE['non_critical_routed_to_tpl1']}/{_TRIAGE['non_critical_total']} non-critical cases sent to a TPL-1 centre past a nearer clinic; entrapment is missed if nobody reports it; and live "
        "WebSockets require a 140-byte SMS/DTMF fallback for rural 2G dead zones.",
    )

    # 8. Feasibility
    _add_heading_1(doc, "8. Feasibility")
    _add_body(
        doc,
        "CodeZero requires zero proprietary roadside hardware—running entirely on existing citizen/paramedic smartphones, "
        "browser Web Speech APIs, and lightweight cloud/state-datacenter FastAPI nodes. A 2-corridor DRSC & 108 EMS pilot on "
        "NH-48 (Chennai) and NH-16 (Odisha) is estimated at ~₹20,000/month in cloud compute and SMS gateway costs. Links to "
        "CoERS, trauma registries and MoRTH iRAD/eDAR are planned, not built.",
    )

    doc.save(DOCX_PATH)


# =========================================================================== #
# Part 2: PPTX — Card 04 Pitch Deck (10 Dark-Themed Tactical Slides)
# =========================================================================== #
BG_DARK = PptRGB(0x02, 0x06, 0x17)      # slate-950
CARD_BG = PptRGB(0x0F, 0x17, 0x2A)      # slate-900
CARD_ALT = PptRGB(0x1E, 0x29, 0x3B)     # slate-800
BORDER_DIM = PptRGB(0x33, 0x41, 0x55)   # slate-700
TXT_MAIN = PptRGB(0xF8, 0xFA, 0xFC)     # slate-50
TXT_MUTED = PptRGB(0x94, 0xA3, 0xB8)    # slate-400
C_EMERALD = PptRGB(0x10, 0xB9, 0x81)
C_AMBER = PptRGB(0xF5, 0x9E, 0x0B)
C_ROSE = PptRGB(0xF4, 0x3F, 0x5E)
C_CYAN = PptRGB(0x22, 0xD3, 0xEE)


def _new_slide(prs: Presentation, slide_num: int, tag: str, title: str, accent: PptRGB) -> object:
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = BG_DARK

    # Top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()

    # Header pill tag
    pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(0.6), PptIn(0.35), PptIn(2.6), PptIn(0.34))
    pill.fill.solid()
    pill.fill.fore_color.rgb = CARD_BG
    pill.line.color.rgb = accent
    pill.line.width = PptPt(1.25)
    ptf = pill.text_frame
    ptf.margin_left = PptIn(0.1)
    ptf.margin_right = PptIn(0.1)
    ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = ptf.paragraphs[0]
    pp.alignment = PP_ALIGN.CENTER
    pr = pp.add_run()
    pr.text = tag.upper()
    pr.font.name = "Calibri"
    pr.font.size = PptPt(10.5)
    pr.font.bold = True
    pr.font.color.rgb = accent

    # Slide title
    tb = slide.shapes.add_textbox(PptIn(0.6), PptIn(0.75), PptIn(12.1), PptIn(0.65))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_top = 0
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.name = "Calibri"
    r.font.size = PptPt(28)
    r.font.bold = True
    r.font.color.rgb = TXT_MAIN

    # Footer
    ft = slide.shapes.add_textbox(PptIn(0.6), PptIn(7.05), PptIn(12.1), PptIn(0.32))
    ftf = ft.text_frame
    ftf.margin_left = 0
    fp = ftf.paragraphs[0]
    fr = fp.add_run()
    fr.text = f"CodeZero  ·  IIT Madras RSIC 2027 (Theme 03: Emergency Care That Saves Crash Victims)  ·  Slide {slide_num}/10"
    fr.font.name = "Calibri"
    fr.font.size = PptPt(10)
    fr.font.color.rgb = TXT_MUTED

    return slide


def _add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    heading: str,
    bullets: list[str],
    accent: PptRGB,
    badge: str | None = None,
) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(left), PptIn(top), PptIn(width), PptIn(height))
    box.fill.solid()
    box.fill.fore_color.rgb = CARD_BG
    box.line.color.rgb = BORDER_DIM
    box.line.width = PptPt(1.0)

    # Top strip on card
    strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(left + 0.08), PptIn(top + 0.04), PptIn(width - 0.16), PptIn(0.05))
    strip.fill.solid()
    strip.fill.fore_color.rgb = accent
    strip.line.fill.background()

    tb = slide.shapes.add_textbox(PptIn(left + 0.2), PptIn(top + 0.16), PptIn(width - 0.4), PptIn(height - 0.28))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0

    if badge:
        bp = tf.paragraphs[0]
        bp.space_after = PptPt(3)
        br = bp.add_run()
        br.text = badge.upper()
        br.font.name = "Consolas"
        br.font.size = PptPt(9.5)
        br.font.bold = True
        br.font.color.rgb = accent
        hp = tf.add_paragraph()
    else:
        hp = tf.paragraphs[0]

    hp.space_after = PptPt(6)
    hr = hp.add_run()
    hr.text = heading
    hr.font.name = "Calibri"
    hr.font.size = PptPt(15.5)
    hr.font.bold = True
    hr.font.color.rgb = TXT_MAIN

    for b in bullets:
        p = tf.add_paragraph()
        p.space_after = PptPt(5)
        r = p.add_run()
        r.text = f"▸  {b}"
        r.font.name = "Calibri"
        r.font.size = PptPt(12)
        r.font.color.rgb = TXT_MUTED


def _add_kpi_tile(slide, left: float, top: float, width: float, height: float, value: str, label: str, accent: PptRGB) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(left), PptIn(top), PptIn(width), PptIn(height))
    box.fill.solid()
    box.fill.fore_color.rgb = CARD_BG
    box.line.color.rgb = accent
    box.line.width = PptPt(1.5)

    tb = slide.shapes.add_textbox(PptIn(left + 0.15), PptIn(top + 0.14), PptIn(width - 0.3), PptIn(height - 0.24))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE

    p1 = tf.paragraphs[0]
    p1.alignment = PP_ALIGN.CENTER
    p1.space_after = PptPt(4)
    r1 = p1.add_run()
    r1.text = value
    r1.font.name = "Consolas"
    r1.font.size = PptPt(26)
    r1.font.bold = True
    r1.font.color.rgb = accent

    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    r2 = p2.add_run()
    r2.text = label
    r2.font.name = "Calibri"
    r2.font.size = PptPt(11.5)
    r2.font.bold = True
    r2.font.color.rgb = TXT_MAIN


def build_pptx() -> None:
    prs = Presentation()
    prs.slide_width = PptIn(13.333)
    prs.slide_height = PptIn(7.5)

    # ------------------------------------------------------------------ #
    # Slide 1: Title
    # ------------------------------------------------------------------ #
    s1 = prs.slides.add_slide(prs.slide_layouts[6])
    s1.background.fill.solid()
    s1.background.fill.fore_color.rgb = BG_DARK

    top_bar = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.12))
    top_bar.fill.solid()
    top_bar.fill.fore_color.rgb = C_ROSE
    top_bar.line.fill.background()

    badge = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(0.8), PptIn(1.15), PptIn(1.9), PptIn(0.58))
    badge.fill.solid()
    badge.fill.fore_color.rgb = C_ROSE
    badge.line.fill.background()
    btf = badge.text_frame
    btf.vertical_anchor = MSO_ANCHOR.MIDDLE
    bp = btf.paragraphs[0]
    bp.alignment = PP_ALIGN.CENTER
    br = bp.add_run()
    br.text = "CodeZero"
    br.font.name = "Consolas"
    br.font.size = PptPt(24)
    br.font.bold = True
    br.font.color.rgb = TXT_MAIN

    tb1 = s1.shapes.add_textbox(PptIn(0.8), PptIn(1.95), PptIn(11.7), PptIn(2.1))
    tf1 = tb1.text_frame
    tf1.word_wrap = True
    p = tf1.paragraphs[0]
    p.space_after = PptPt(10)
    r = p.add_run()
    r.text = "Autonomous Golden-Hour Crash Orchestration"
    r.font.name = "Calibri"
    r.font.size = PptPt(42)
    r.font.bold = True
    r.font.color.rgb = TXT_MAIN

    p2 = tf1.add_paragraph()
    r2 = p2.add_run()
    r2.text = "IIT Madras Road Safety Innovation Challenge & Hackathon (RSIC) 2027  |  Theme 03: Emergency Care That Saves Crash Victims"
    r2.font.name = "Calibri"
    r2.font.size = PptPt(17)
    r2.font.color.rgb = C_CYAN

    # 4-pillar strip on title slide
    pillars = [
        ("Q1 · PUBLIC SHIELD", "Good Samaritan Receipt", C_EMERALD),
        ("Q2 · 108 & RESCUE", "TPL Routing + Voice", C_AMBER),
        ("Q3 · HOSPITAL ER", "Warm-Arrival Board", C_ROSE),
        ("Q4 · TRAFFIC POLICE", "18-Field eDAR Draft", C_CYAN),
    ]
    for idx, (ptag, psub, pcol) in enumerate(pillars):
        _add_kpi_tile(s1, 0.8 + idx * 3.0, 4.45, 2.75, 1.3, ptag.split("·")[0].strip(), f"{ptag.split('·')[1].strip()}\n{psub}", pcol)

    tb_auth = s1.shapes.add_textbox(PptIn(0.8), PptIn(6.3), PptIn(11.7), PptIn(0.6))
    atf = tb_auth.text_frame
    ap = atf.paragraphs[0]
    ar = ap.add_run()
    ar.text = "Avaneesh Subramaniam  ·  3rd Year B.E Computer Science & Engineering, Chennai Institute of Technology (CIT)  ·  Card 04 Pitch Deck"
    ar.font.name = "Calibri"
    ar.font.size = PptPt(13)
    ar.font.color.rgb = TXT_MUTED

    # ------------------------------------------------------------------ #
    # Slide 2: 1. Novelty
    # ------------------------------------------------------------------ #
    s2 = _new_slide(prs, 2, "1. Novelty", "Four Engineering Breakthroughs Built for Indian Highways", C_CYAN)
    _add_card(
        s2, 0.6, 1.55, 5.95, 2.5,
        "Patient-Needs Trauma Routing",
        [
            "Replaces blind shortest-distance dispatch with what this patient needs (CT, ICU, neurosurgery, blood bank), then drive time.",
            "Rules out hospitals that lack a needed service. If none in range has it all, uses the nearest with CT and ICU and flags the gap.",
        ],
        C_EMERALD, "CAPABILITY FIRST",
    )
    _add_card(
        s2, 6.78, 1.55, 5.95, 2.5,
        "Good Samaritan Intake Receipt (MVA Sec 134A)",
        [
            "Issues a timestamped, SHA-256-hashed receipt citing Section 134A, Motor Vehicles Act 1988 and Rules 168-169, CMVR 1989.",
            "A record of voluntary assistance, not a legal instrument. No name or phone number is stored.",
        ],
        C_CYAN, "INTAKE RECEIPT",
    )
    _add_card(
        s2, 0.6, 4.25, 5.95, 2.5,
        "Dual-Mode Highway Triage",
        [
            "Combines bilingual voice intake with always-accessible 1-Tap Visual Emergency Icons (Trauma/Bleeding, Unconscious, Multi-Vehicle, Cardiac/Breathing).",
            "Lightweight Web Audio 300–3400 Hz speech-band clarity check (< 35%) switches to 1-Tap Visual Icons + kinematic fallback — no uncalibrated dB SPL claims.",
        ],
        C_ROSE, "FAIL-SAFE AUDIO GUARDRAIL",
    )
    _add_card(
        s2, 6.78, 4.25, 5.95, 2.5,
        "4-Sector Real-Time WebSocket Sync",
        [
            "Single crash payload broadcasts simultaneously to Citizen, 108 Paramedic, Hospital ER, and Traffic Police.",
            f"Gives the ER advance notice and drafts an 18-field report (est. ~{MANUAL_MIN} min manual entry, assumption).",
        ],
        C_AMBER, "SHARED STATE",
    )

    # ------------------------------------------------------------------ #
    # Slide 3: 2. The Solution
    # ------------------------------------------------------------------ #
    s3 = _new_slide(prs, 3, "2. The Solution", "How CodeZero Synchronizes Every Golden-Hour Stakeholder", C_EMERALD)
    _add_card(
        s3, 0.6, 1.55, 5.95, 2.5,
        "Q1 · Public & Bystander Shield",
        [
            "Captures crash telemetry (GPS, G-force, rollover) with Dual-Mode Voice + 1-Tap Visual Emergency Icons (voice in Tamil and English; Odia and Hindi voice planned).",
            "Issues a SHA-256-hashed Good Samaritan Intake Receipt citing Section 134A, Motor Vehicles Act 1988 and Rules 168-169, CMVR 1989.",
        ],
        C_EMERALD, "CITIZEN INTAKE",
    )
    _add_card(
        s3, 6.78, 1.55, 5.95, 2.5,
        "Q2 · 108 Ambulance & Heavy Rescue",
        [
            "Dual-Mode Voice + 1-Tap Visual Emergency Icons with 300–3400 Hz speech-band clarity fallback.",
            "Matches hospitals to patient needs. Requests VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule).",
        ],
        C_AMBER, "EMS & RESCUE",
    )
    _add_card(
        s3, 0.6, 4.25, 5.95, 2.5,
        "Q3 · Hospital ER 'Warm-Arrival' Board",
        [
            "Live ambulance ETA countdown + pulsing CRITICAL (ISS > 15) trauma alert and extracted patient vitals.",
            "Auto-dispatches 4-item department checklist: Trauma Bay & CT, Blood Bank MTP, Surgical Team, and Airway prep.",
        ],
        C_ROSE, "TRAUMA BAY PREP",
    )
    _add_card(
        s3, 6.78, 4.25, 5.95, 2.5,
        "Q4 · Traffic Police & CoERS Sanjaya / eDAR",
        [
            "Drafts 18 iRAD/eDAR-style fields with GPS pin, highway geometry, impact G-force, and a preset blackspot flag in the demo corridors.",
            f"Saved locally; CCTNS/iRAD submission is planned. Est. ~{MANUAL_MIN} min manual entry (assumption).",
        ],
        C_CYAN, "eDAR DRAFT",
    )

    # ------------------------------------------------------------------ #
    # Slide 4: 3. Current Stage
    # ------------------------------------------------------------------ #
    s4 = _new_slide(prs, 4, "3. Current Stage", "Working Full-Stack PoC + 100-Scenario Synthetic Stress-Test", C_AMBER)
    _add_kpi_tile(s4, 0.6, 1.55, 2.85, 1.4, f"{_CONF['rate_pct']}%", f"RULE-CONFORMANCE (partly circular)\n({_CONF['conforming']}/{_CONF['critical_incidents']} simulated critical cases)", C_EMERALD)
    _add_kpi_tile(s4, 3.68, 1.55, 2.85, 1.4, f"{_LAT['mean_ms']:.2f} ms", f"In-Process Rule Evaluation\n({_LAT['p95_ms']:.2f} ms p95, deterministic)", C_CYAN)
    _add_kpi_tile(s4, 6.76, 1.55, 2.85, 1.4, f"{_EXT['accuracy_pct']}%", "Rescue Rule Check\n(circular: label = rule)", C_AMBER)
    _add_kpi_tile(s4, 9.84, 1.55, 2.89, 1.4, f"{_CLARITY['cohort_d_fallback_rate_pct']}%", "Simulated Clarity Fallback\n(<35% speech-band ratio)", C_ROSE)

    _add_card(
        s4, 0.6, 3.2, 5.95, 3.55,
        "What the PoC Does (run_eval.py, seed=2027)",
        [
            "Full FastAPI + SQLite + Nationwide OSM Overpass/OSRM (optional Google Maps) + React/Leaflet/Web Audio workbench.",
            f"100 simulated scenarios (synthetic inputs): {_TRIAGE['under_triaged_count']}/{_TRIAGE['ground_truth_critical_incidents']} under-triaged; {_S['edar']['fields_populated']}/{_S['edar']['fields_possible']} eDAR fields filled. {BASELINE_TEXT}",
            "Deterministic auditable rules govern safety-critical hospital routing & eDAR; STT AI operates at bilingual voice intake.",
        ],
        C_EMERALD, "MEASURED PROOF",
    )
    _add_card(
        s4, 6.78, 3.2, 5.95, 3.55,
        "Honest Failure Trade-Offs (CoERS Rule #02)",
        [
            f"Minor trauma skips nearer clinics: {_TRIAGE['non_critical_routed_to_tpl1']}/{_TRIAGE['non_critical_total']} Cohort A non-critical cases went to TPL-1; needs a lower bar for minor tiers.",
            "Missed entrapment: a trapped car occupant is missed if nobody reports it, because rescue never fires on G-force alone.",
            "Static 6-hospital JSON & regex transcript parser today; live CT/ICU heartbeats and ASR WER calibration are next.",
        ],
        C_ROSE, "KNOWN LIMITATIONS",
    )

    # ------------------------------------------------------------------ #
    # Slide 5: Working prototype (screenshots of the app on preset demo data)
    # ------------------------------------------------------------------ #
    sp = _new_slide(prs, 5, "Working Prototype", "Nearest Clinic Bypassed, ER Told Before Arrival", C_EMERALD)
    for left, name, accent, badge, heading, text in (
        (0.6, "routing.jpg", C_EMERALD, "Step 1 · Routing",
         "Clinic ruled out, trauma centre chosen",
         "Sriperumbudur PHC (6 min) has no CT, ICU, neurosurgery or blood bank, so it is ruled out with the reasons shown. "
         "Saveetha (14 min) is chosen."),
        (6.78, "phone_and_er.jpg", C_CYAN, "Step 2 · Bystander and ER",
         "Phone and ER board stay in sync",
         "First-aid steps in Tamil and English and the intake receipt on the phone; the ER board shows arrival times and "
         "locks the trauma bay."),
    ):
        pic = sp.shapes.add_picture(str(Path(__file__).resolve().parent / "deck_images" / name), PptIn(left), PptIn(1.5), width=PptIn(5.95))
        pic.line.color.rgb = BORDER_DIM
        _add_card(sp, left, 5.25, 5.95, 1.4, heading, [text], accent, badge)
    note = sp.shapes.add_textbox(PptIn(0.6), PptIn(6.7), PptIn(12.1), PptIn(0.3)).text_frame
    note.margin_left = 0
    run = note.paragraphs[0].add_run()
    run.text = "Simulated crash on preset demo data. The green line is a direct line, not the road route; ambulance arrival at the scene is assumed."
    run.font.name = "Calibri"
    run.font.size = PptPt(11)
    run.font.color.rgb = TXT_MUTED

    # ------------------------------------------------------------------ #
    # Slide 6: 4. Road Safety Impact
    # ------------------------------------------------------------------ #
    s5 = _new_slide(prs, 6, "4. Road Safety Impact", "India: 36.7 Deaths per 100 Road Accidents in 2025", C_ROSE)
    _add_kpi_tile(s5, 0.6, 1.55, 3.85, 1.45, "36.7 / 100", "Deaths per 100 Accidents, 2025\n(MoRTH; 36.3 in 2024)", C_ROSE)
    _add_kpi_tile(s5, 4.74, 1.55, 3.85, 1.45, "Fewer Transfers", "Goal, not yet measured\nRoute first to a hospital with CT and ICU", C_EMERALD)
    _add_kpi_tile(s5, 8.88, 1.55, 3.85, 1.45, f"~{MANUAL_MIN} min", "Est. Manual Entry / Report\n(Assumption, not measured)", C_CYAN)

    _add_card(
        s5, 0.6, 3.25, 12.13, 3.5,
        "Golden-Hour KPIs to Measure in a Pilot",
        [
            "Pre-Hospital Triage: Turn voice notes into structured ISS/GCS alerts so the 108 handoff is not blind.",
            "Door-to-CT Compression: Ask the ER to hold the CT scanner, O-Negative Massive Transfusion Protocol, and Neurosurgery before ambulance arrival.",
            "Citizen Participation: Timestamped Good Samaritan Intake Receipt citing Section 134A, Motor Vehicles Act 1988 and Rules 168-169, CMVR 1989.",
            "Data-Driven Blackspot Enforcement: Drafts carry a preset blackspot ID in the two demo corridors. A Sanjaya link is planned.",
        ],
        C_AMBER, "SYSTEM-WIDE IMPACT",
    )

    # ------------------------------------------------------------------ #
    # Slide 7: 5. Feasibility & Adoption
    # ------------------------------------------------------------------ #
    s6 = _new_slide(prs, 7, "5. Feasibility & Adoption", "Zero Roadside Hardware · ~₹20,000/Month Two-Corridor Pilot", C_EMERALD)
    _add_card(
        s6, 0.6, 1.55, 5.95, 5.2,
        "Zero-Hardware Software Deployment",
        [
            "Runs on existing citizen smartphones, 108 ambulance tablets, and hospital ER browsers—no roadside IoT retrofit required.",
            "Browser-native Web Speech API + deterministic Python engines run on a single lightweight cloud/state VM.",
            "Dual-Mode Voice + 1-Tap Visual Icons works on any standard smartphone browser with zero custom DSP hardware.",
            "Has REST and WebSocket APIs. Integration with 108 CAD consoles is planned.",
        ],
        C_EMERALD, "INFRASTRUCTURE-LIGHT",
    )
    _add_card(
        s6, 6.78, 1.55, 5.95, 5.2,
        "NH-48 & NH-16 Pilot Economics (~₹20,000 / mo)",
        [
            "Target Pilot: Chennai–Sriperumbudur (NH-48) & Khordha–Bhubaneswar (NH-16) with 108 EMS & District Road Safety Committees (DRSC).",
            "Monthly Cloud & Gateway Opex (~₹20,000/mo): Managed FastAPI/WS node, encrypted audit storage, and A2P DLT SMS backup alerts.",
            "Adoption Incentive for Hospitals: Warm-arrival CT/blood prep cuts ER chaos without changing existing HMS software.",
            f"Adoption Incentive for Police: a pre-filled draft instead of est. ~{MANUAL_MIN} min manual entry (assumption).",
        ],
        C_CYAN, "PILOT BUDGET & ROLLOUT",
    )

    # ------------------------------------------------------------------ #
    # Slide 8: 6. Scalability
    # ------------------------------------------------------------------ #
    s7 = _new_slide(prs, 8, "6. Scalability", "Built to Plug Into India's National Road Safety Stack", C_CYAN)
    _add_card(
        s7, 0.6, 1.55, 3.85, 5.2,
        "Hospital Capability Data",
        [
            "Routing reads a table of hospital tiers and capabilities (our tiers, modelled on CoERS preparedness scoring). Today it is demo data.",
            "Adding a new state highway corridor requires only a JSON/API capability feed—zero engine rewrites.",
        ],
        C_EMERALD, "CAPABILITY LAYER",
    )
    _add_card(
        s7, 4.74, 1.55, 3.85, 5.2,
        "Institutional Trauma Registry",
        [
            "Structured ParamedicVitals (GCS, BP, ISS tier, injuries) and Door-to-CT projections map cleanly to hospital trauma registries.",
            "Could support a later audit of secondary transfers and outcomes.",
        ],
        C_AMBER, "CLINICAL LAYER",
    )
    _add_card(
        s7, 8.88, 1.55, 3.85, 5.2,
        "Sanjaya & iRAD / eDAR",
        [
            "18-field draft modelled on iRAD/eDAR. CCTNS/iRAD submission is planned, and the field mapping is not yet confirmed.",
            "A link to Sanjaya blackspot data is planned. Today the flag is a preset value in the two demo corridors.",
        ],
        C_CYAN, "ENFORCEMENT LAYER",
    )

    # ------------------------------------------------------------------ #
    # Slide 9: 7. Team
    # ------------------------------------------------------------------ #
    s8 = _new_slide(prs, 9, "7. Team", "Solo Engineering Execution from Architecture to Benchmark", C_AMBER)
    _add_card(
        s8, 0.6, 1.55, 7.2, 5.2,
        "Avaneesh Subramaniam — Solo Developer",
        [
            "3rd Year B.E Computer Science & Engineering, Chennai Institute of Technology (CIT), Chennai.",
            "Architected and built the complete FastAPI + WebSocket orchestration backend and 4 modular decision engines.",
            "Designed Dual-Mode Highway Triage (Voice + 1-Tap Visual Icons), tier-based hospital routing, and 18-field eDAR compiler.",
            "Built the 100-Scenario Synthetic Stress-Test (run_eval.py), honest failure-mode analysis, and 4-quadrant React console.",
        ],
        C_AMBER, "LEAD & SOLE BUILDER",
    )
    _add_card(
        s8, 8.05, 1.55, 4.68, 5.2,
        "Delivered Artifacts",
        [
            "FastAPI + SQLite + OSM Overpass / Google Maps",
            "React + Leaflet (OpenFreeMap) + Web Audio",
            "100-Scenario Synthetic Stress-Test (eval_results.json)",
            "CoERS Rule #02 Analysis (FAILURE_MODES.md)",
            "One-Command Launchers (run.bat / run.sh)",
        ],
        C_EMERALD, "REPOSITORY SCOPE",
    )

    # ------------------------------------------------------------------ #
    # Slide 10: 8. Roadmap
    # ------------------------------------------------------------------ #
    s9 = _new_slide(prs, 10, "8. Roadmap", "Closing the Gap from PoC to Highway Production", C_EMERALD)
    _add_card(
        s9, 0.6, 1.55, 3.85, 5.2,
        "Phase 1 · Live Hospital Heartbeats",
        [
            "Replace static hospitals_tpl.json with HL7/FHIR & 1-tap nurse availability pings.",
            "15-minute heartbeat TTL auto-downgrades hospitals if CT or ICU goes offline, plus paramedic 1-tap divert override.",
            "Set a clinician-approved lower bar for minor injuries to prevent ER crowding.",
        ],
        C_EMERALD, "Q1–Q2 POST-HACKATHON",
    )
    _add_card(
        s9, 4.74, 1.55, 3.85, 5.2,
        "Phase 2 · 2G Dead-Zone Fallback",
        [
            "Implement 140-byte binary SMS / USSD crash packet for rural stretches where WebSocket/4G drops.",
            "Add offline DTMF keypad IVR triage ('Press 1 if awake, 2 pain, 3 unresponsive') for 2G rural corridors.",
            "Multi-sensor crash confirmation + 10s cancel prompt.",
        ],
        C_AMBER, "RESILIENCE & FIELD HARDENING",
    )
    _add_card(
        s9, 8.88, 1.55, 3.85, 5.2,
        "Phase 3 · CoERS Sandbox & Pilot",
        [
            "Field-validate Dual-Mode Voice + 1-Tap Visual Icon usability with 108 EMS crews across Tamil/Odia/Hindi corridors.",
            "Integrate live Sanjaya blackspot API and MoRTH iRAD/eDAR sandbox endpoints.",
            "Launch 60-day shadow pilot with 108 EMS & DRSC on NH-48 (Chennai) and NH-16 (Odisha).",
        ],
        C_CYAN, "NATIONAL DEPLOYMENT",
    )

    prs.save(PPTX_PATH)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    build_docx()
    build_pptx()
    print(f"Generated: {DOCX_PATH} ({DOCX_PATH.stat().st_size / 1024:.1f} KB)")
    print(f"Generated: {PPTX_PATH} ({PPTX_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
