from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Optional

from app.models.schemas import CodeZeroState, IncidentSummary, StatusStage

DB_PATH = Path(os.getenv("CODEZERO_DB_PATH") or (Path(__file__).resolve().parent / "data" / "codezero.db"))

NOT_ASSIGNED = "Not assigned"


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the SQLite incidents table if it does not already exist."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                scenario_key TEXT,
                corridor_id TEXT NOT NULL,
                road_name TEXT NOT NULL,
                iss_risk_tier TEXT NOT NULL,
                selected_hospital_name TEXT NOT NULL,
                eta_minutes REAL NOT NULL,
                peak_g_force REAL NOT NULL,
                speech_clarity_ratio REAL NOT NULL DEFAULT 0.78,
                fallback_triggered INTEGER NOT NULL,
                extrication_unit_dispatched INTEGER NOT NULL,
                status_stage TEXT NOT NULL DEFAULT 'TRIAGED',
                created_at_epoch REAL NOT NULL,
                triggered_at_ist TEXT NOT NULL,
                edar_case_id TEXT,
                geo_source TEXT NOT NULL DEFAULT 'STATIC_CORRIDOR_FALLBACK',
                state_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_incidents_created
            ON incidents (created_at_epoch DESC)
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(incidents)").fetchall()}
        if "speech_clarity_ratio" not in cols:
            conn.execute("ALTER TABLE incidents ADD COLUMN speech_clarity_ratio REAL NOT NULL DEFAULT 0.78")
        conn.commit()


def save_incident(state: CodeZeroState) -> None:
    """Persist or update a CodeZeroState record in SQLite."""
    if not state.incident_id or not state.crash_input or not state.paramedic_vitals:
        return

    created_epoch = state.created_at_epoch or time.time()
    road_name = (
        state.resolved_road_name
        or state.crash_input.highway_km_marker
        or (state.edar_police_report.highway_km_marker if state.edar_police_report else state.corridor_id)
        or "Highway Corridor"
    )
    edar_id = state.edar_police_report.edar_case_id if state.edar_police_report else None

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO incidents (
                incident_id, scenario_key, corridor_id, road_name, iss_risk_tier,
                selected_hospital_name, eta_minutes, peak_g_force, speech_clarity_ratio,
                fallback_triggered, extrication_unit_dispatched, status_stage,
                created_at_epoch, triggered_at_ist, edar_case_id, geo_source, state_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(incident_id) DO UPDATE SET
                status_stage = excluded.status_stage,
                road_name = excluded.road_name,
                state_json = excluded.state_json
            """,
            (
                state.incident_id,
                state.scenario_key,
                state.corridor_id or state.crash_input.corridor_id,
                road_name,
                state.paramedic_vitals.iss_risk_tier,
                state.selected_hospital.name if state.selected_hospital else NOT_ASSIGNED,
                float(state.selected_hospital.eta_minutes) if state.selected_hospital else 0.0,
                float(state.crash_input.peak_g_force),
                float(state.crash_input.speech_clarity_ratio),
                1 if state.paramedic_vitals.fallback_triggered else 0,
                1 if state.extrication_unit_dispatched else 0,
                state.status_stage,
                float(created_epoch),
                state.triggered_at_ist or "",
                edar_id,
                state.geo_source,
                state.model_dump_json(),
            ),
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(incidents)").fetchall()}
        if "speech_clarity_ratio" not in cols:
            conn.execute("ALTER TABLE incidents ADD COLUMN speech_clarity_ratio REAL NOT NULL DEFAULT 0.78")
        conn.commit()


def list_incidents(limit: int = 50) -> list[IncidentSummary]:
    """Return recent incidents ordered newest-first for the live operations queue."""
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT
                incident_id, scenario_key, corridor_id, road_name, iss_risk_tier,
                selected_hospital_name, eta_minutes, peak_g_force, speech_clarity_ratio,
                fallback_triggered, extrication_unit_dispatched, status_stage,
                created_at_epoch, triggered_at_ist, edar_case_id, geo_source
            FROM incidents
            ORDER BY created_at_epoch DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        IncidentSummary(
            incident_id=r["incident_id"],
            scenario_key=r["scenario_key"],
            corridor_id=r["corridor_id"],
            road_name=r["road_name"],
            iss_risk_tier=r["iss_risk_tier"],
            selected_hospital_name=r["selected_hospital_name"],
            eta_minutes=None if r["selected_hospital_name"] == NOT_ASSIGNED else float(r["eta_minutes"]),
            peak_g_force=float(r["peak_g_force"]),
            speech_clarity_ratio=float(r["speech_clarity_ratio"]),
            fallback_triggered=bool(r["fallback_triggered"]),
            extrication_unit_dispatched=bool(r["extrication_unit_dispatched"]),
            status_stage=r["status_stage"],
            created_at_epoch=float(r["created_at_epoch"]),
            triggered_at_ist=r["triggered_at_ist"],
            edar_case_id=r["edar_case_id"],
            geo_source=r["geo_source"],
        )
        for r in rows
    ]


def get_incident(incident_id: str) -> Optional[CodeZeroState]:
    """Load a full persisted CodeZeroState by incident_id."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT state_json FROM incidents WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()
    if row is None:
        return None
    return CodeZeroState.model_validate(json.loads(row["state_json"]))


def get_latest_incident() -> Optional[CodeZeroState]:
    """Load the most recent persisted incident, if any."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT state_json FROM incidents ORDER BY created_at_epoch DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return CodeZeroState.model_validate(json.loads(row["state_json"]))


def update_incident_stage(incident_id: str, stage: StatusStage) -> Optional[CodeZeroState]:
    """Update status_stage for an incident in SQLite and return the updated CodeZeroState."""
    state = get_incident(incident_id)
    if state is None:
        return None

    updated = state.model_copy(update={"status_stage": stage})
    if stage == "EDAR_SUBMITTED" and updated.edar_police_report is not None:
        updated = updated.model_copy(
            update={
                "edar_police_report": updated.edar_police_report.model_copy(
                    update={"irad_sync_status": "SUBMITTED_TO_CCTNS_IRAD"}
                )
            }
        )

    with _connect() as conn:
        conn.execute(
            """
            UPDATE incidents
            SET status_stage = ?, state_json = ?
            WHERE incident_id = ?
            """,
            (stage, updated.model_dump_json(), incident_id),
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(incidents)").fetchall()}
        if "speech_clarity_ratio" not in cols:
            conn.execute("ALTER TABLE incidents ADD COLUMN speech_clarity_ratio REAL NOT NULL DEFAULT 0.78")
        conn.commit()
    return updated
