"""Runtime settings, read from the environment on each call so demos and tests can change them."""

from __future__ import annotations

import os

DEFAULT_MAX_BYPASS_MIN = 20.0
DEFAULT_SCENE_ETA_MIN = 10.0


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got '{raw}'") from exc
    if not 0 <= value < float("inf"):
        raise ValueError(f"{name} must be a finite number >= 0, got '{raw}'")
    return value


def max_bypass_minutes() -> float:
    """Most extra minutes a patient may be driven past the nearest facility (assumption, not a clinical standard)."""
    return _float_env("CODEZERO_MAX_BYPASS_MIN", DEFAULT_MAX_BYPASS_MIN)


def scene_eta_minutes() -> float:
    """Assumed minutes for an ambulance to reach the crash when no base location is on file."""
    return _float_env("CODEZERO_SCENE_ETA_MIN", DEFAULT_SCENE_ETA_MIN)


def demo_offline() -> bool:
    """DEMO_OFFLINE=1: preset data only, and no network calls."""
    return os.getenv("DEMO_OFFLINE", "").strip().lower() in ("1", "true", "yes")


def rate_limit_per_minute() -> int:
    """State-changing requests allowed per client address. Devices behind the Vite proxy share one address."""
    return int(_float_env("CODEZERO_RATE_LIMIT_PER_MIN", 60))


def allowed_origins() -> list[str]:
    """Browser origins allowed besides the page's own host. Comma-separated CODEZERO_ALLOWED_ORIGINS."""
    raw = os.getenv("CODEZERO_ALLOWED_ORIGINS", "").strip()
    if raw:
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 4173)]
