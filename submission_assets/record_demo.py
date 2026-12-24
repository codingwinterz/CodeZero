"""
Cinematic Zero-Lag 1080p 30 FPS Demo Video + Calm 1.0x Voiceover Generator for CodeZero
IIT Madras RSIC 2027 - Card 03 (Max 2:00 Demo Video)

Pipeline:
  1. Calm 1.0x broadcast narration (~125 WPM, 0% speed-up, 0.35s beat padding) via edge-tts
  2. Deterministic 30 fps Three.js 3D highway crash + stick-figure intro (intro_3d.html)
  3. Live upgraded CodeZero UI capture (Golden-Hour Hero Strip, 7/5 Map + Cards,
     Speech-Clarity Gate (< 35% speech-band ratio) + Bilingual Voice, Bystander & ER Mobile Mirror + Bay Lock)
  4. Deterministic 30 fps animated Impact Outro card (outro_card.html)
  5. Seamless 30 fps FFmpeg xfade crossfades -> submission_assets/CodeZero_Demo_Video.mp4

Run with:
  backend/.venv/Scripts/python.exe submission_assets/record_demo.py
"""

from __future__ import annotations

import asyncio
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

import edge_tts
import imageio_ffmpeg
import numpy as np
from playwright.async_api import async_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
ASSETS_DIR = Path(__file__).resolve().parent
WORK_DIR = ASSETS_DIR / "render_tmp"
AUDIO_DIR = WORK_DIR / "audio"
SHOTS_DIR = WORK_DIR / "shots"
DEMO_DB_PATH = WORK_DIR / "demo_codezero.db"
INTRO_HTML = ASSETS_DIR / "intro_3d.html"
INTRO_BLENDER_MP4 = ASSETS_DIR / "intro_blender.mp4"
OUTRO_HTML = ASSETS_DIR / "outro_card.html"
FINAL_VIDEO_PATH = ASSETS_DIR / "CodeZero_Demo_Video.mp4"

UVICORN_EXE = BACKEND_DIR / ".venv" / "Scripts" / "uvicorn.exe"
if not UVICORN_EXE.exists():
    UVICORN_EXE = BACKEND_DIR / ".venv" / "bin" / "uvicorn"

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 30
XFADE_SEC = 0.50

# Tight, dynamic broadcast pacing (~145 words -> ~70-75s total, strictly < 105s)
SEGMENTS: list[tuple[str, str]] = [
    (
        "b1",
        "On Indian highways, severe crashes claim lives inside the Golden Hour. "
        "Bystanders hesitate out of legal fear, loud traffic masks calls, "
        "and ambulances lose minutes at clinics lacking trauma care.",
    ),
    (
        "b2",
        "CodeZero orchestrates every sector at once. On NH-48, deterministic rules "
        "bypass Sriperumbudur Primary Health Centre and route to Saveetha "
        "Apex Trauma Centre, listed with C.T. and I.C.U. beds in our demo data.",
    ),
    (
        "b3",
        "In loud highway traffic, our three-hundred to thirty-four-hundred hertz "
        "speech-clarity gate detects degraded voice ratio below thirty-five percent, "
        "blocks unreliable audio parsing, and switches to One-Tap Visual Emergency Icons "
        "with conservative kinematic fallback.",
    ),
    (
        "b4",
        "CodeZero also links the roadside to the trauma bay. Bystanders receive a timestamped "
        "Good Samaritan intake receipt citing Section 134A of the Motor Vehicles Act, "
        "plus bilingual safety guidance. Simultaneously, the receiving E.R. sees "
        "the vitals and a preparation checklist, and acknowledges the trauma bay.",
    ),
    (
        "b5",
        "One crash report, four responders, and a reason for every decision. All results so far are synthetic. Thank you.",
    ),
]

CAPTIONS = {
    "b2": "Rule-Based Routing (Preset Demo Data) → Bypasses PHC (No CT/ICU) for Saveetha Apex Trauma",
    "b3": "300–3400 Hz Speech-Clarity Gate (<35%) → Switches to 1-Tap Visual Emergency Icons & Kinematic Fallback",
    "b4": "Bystander Smartphone (Good Samaritan Intake Receipt) ↔ Hospital ER Trauma Bay Lock",
}

UI_OVERLAY_JS = r"""
(() => {
  if (window.__czDemo) return;
  const style = document.createElement('style');
  style.textContent = `
    .cz-demo-focus { box-shadow: 0 0 0 2.5px #10B981, 0 12px 32px rgba(16,185,129,0.28) !important; }
    #cz-caption {
      position: fixed; left: 0; right: 0; bottom: 14px; margin: 0 auto;
      width: max-content; max-width: 1640px; padding: 10px 26px; border-radius: 999px;
      background: rgba(9, 15, 29, 0.95); border: 1.5px solid #38BDF8; color: #F8FAFC;
      font: 700 18px/1.35 Inter, 'Segoe UI', sans-serif; text-align: center;
      pointer-events: none; z-index: 3000; box-shadow: 0 8px 28px rgba(0, 0, 0, 0.6);
    }
    [aria-live="polite"] { display: none !important; }
  `;
  document.head.appendChild(style);
  const cap = document.createElement('div');
  cap.id = 'cz-caption';
  document.body.appendChild(cap);
  window.__czDemo = {
    caption(t) { cap.textContent = t || ''; cap.style.display = t ? 'block' : 'none'; },
    clear() { document.querySelectorAll('.cz-demo-focus').forEach(e => e.classList.remove('cz-demo-focus')); },
    focusText(selector, text) {
      this.clear();
      const hits = Array.from(document.querySelectorAll(selector)).filter(e => (e.textContent || '').includes(text));
      hits.sort((a, b) => a.textContent.length - b.textContent.length);
      if (hits[0]) hits[0].classList.add('cz-demo-focus');
    },
  };
})();
"""


def get_media_duration(path: Path) -> float:
    proc = subprocess.run([FFMPEG_EXE, "-i", str(path)], capture_output=True, text=True, check=False)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        raise RuntimeError(f"Could not parse duration of {path}:\n{proc.stderr}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


async def synthesize_calm_tts(
    text: str,
    out_path: Path,
    voice: str = "en-US-AndrewMultilingualNeural",
) -> None:
    # Broadcast-grade voiceover (Andrew Multilingual, +4% pace, -2Hz warm resonance) with retry
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice, rate="+4%", pitch="-2Hz")
            await communicate.save(str(out_path))
            return
        except Exception as exc:
            last_exc = exc
            await asyncio.sleep(1.5 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def generate_sound_design_bed(total_dur: float, out_wav: Path, sr: int = 44100) -> None:
    """Synthesize a dark ambient synth pulse + soft whoosh/siren risers at t=5s, 9s, 14s."""
    n = int(math.ceil(total_dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    # 1. Dark ambient D-minor sub-pad with subtle 60 BPM cinema pulse
    pulse = 0.62 + 0.38 * np.sin(2.0 * np.pi * 0.5 * t)
    pad = (
        0.52 * np.sin(2.0 * np.pi * 73.42 * t)
        + 0.30 * np.sin(2.0 * np.pi * 110.00 * t + 0.4)
        + 0.18 * np.sin(2.0 * np.pi * 146.83 * t + 1.1)
    ) * pulse

    # Stereo shimmer detune
    left = pad + 0.08 * np.sin(2.0 * np.pi * 220.6 * t) * pulse
    right = pad + 0.08 * np.sin(2.0 * np.pi * 219.4 * t) * pulse

    # Smooth fade-in (1.2s) and fade-out (2.2s)
    fade_in = np.clip(t / 1.2, 0.0, 1.0)
    fade_out = np.clip((total_dur - t) / 2.2, 0.0, 1.0)
    env = fade_in * fade_out
    left *= env
    right *= env

    # 2. Soft whoosh + subtle distant siren risers at t = 5.0s, 9.0s, 14.0s
    rng = np.random.default_rng(2027)
    for idx, center_t in enumerate((5.0, 9.0, 14.0)):
        if center_t >= total_dur:
            continue
        dt = t - center_t
        mask = np.abs(dt) <= 0.85
        if not np.any(mask):
            continue
        dm = dt[mask]
        # Asymmetric swell peaking just at transition
        w_env = np.exp(-((dm + 0.08) / 0.36) ** 2)
        noise = rng.normal(0.0, 1.0, size=dm.shape[0])
        # Simple moving-average low-pass for silky cinema whoosh
        kernel = np.ones(18, dtype=np.float64) / 18.0
        whoosh = np.convolve(noise, kernel, mode="same") * w_env * 0.55

        # Subtle harmonic siren riser (more pronounced at t=9s ambulance cut & t=14s UI reveal)
        f0 = 320.0 if idx == 0 else (420.0 if idx == 1 else 360.0)
        f1 = 520.0 if idx == 0 else (680.0 if idx == 1 else 620.0)
        prog = np.clip((dm + 0.85) / 1.70, 0.0, 1.0)
        freq = f0 + (f1 - f0) * (prog ** 1.4)
        phase = np.cumsum(2.0 * np.pi * freq / sr)
        riser = np.sin(phase) * w_env * (0.22 if idx == 1 else 0.14)

        left[mask] += whoosh + riser
        right[mask] += whoosh * 0.92 + riser * 1.05

    # Normalize gently to ~0.85 peak (volume=-20dB applied cleanly in FFmpeg amix)
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    stereo = np.stack([left / peak * 0.85, right / peak * 0.85], axis=1)
    pcm = np.clip(stereo * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def mix_voice_with_sound_design(voice_m4a: Path, out_m4a: Path) -> None:
    total_dur = get_media_duration(voice_m4a)
    bed_wav = AUDIO_DIR / "sound_design_bed.wav"
    generate_sound_design_bed(total_dur, bed_wav)

    subprocess.run(
        [
            FFMPEG_EXE, "-y",
            "-i", str(voice_m4a),
            "-i", str(bed_wav),
            "-filter_complex",
            "[0:a]volume=1.0[vo];[1:a]volume=-20dB[bed];"
            "[vo][bed]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.95[aout]",
            "-map", "[aout]",
            "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "192k",
            str(out_m4a),
        ],
        check=True,
        capture_output=True,
    )
    print(f"[SFX] Mixed -20 dB dark ambient pulse + risers (t=5s, 9s, 14s) -> {out_m4a.name}")


def prepare_blender_intro_segment(blender_mp4: Path, out_mp4: Path, target_dur: float) -> None:
    """Burn clean single bottom subtitles onto intro_blender.mp4 and match target_dur @ 30 fps."""
    src_dur = get_media_duration(blender_mp4)
    pad_sec = max(0.0, round(target_dur - src_dur + 0.05, 3))
    font_path = "C\\:/Windows/Fonts/segoeuib.ttf"

    vf_parts = [f"fps={FPS}", "scale=1920:1080", "format=yuv420p"]
    if pad_sec > 0.02:
        vf_parts.append(f"tpad=stop_mode=clone:stop_duration={pad_sec:.3f}")

    # Clean single bottom subtitle per shot (zero duplicate HUD boxes, zero fake dB SPL)
    sub_specs = [
        (0.2, 4.9, "Golden-Hour Crisis: Severe Highway Crashes Leave Minutes to Save a Life"),
        (5.1, 8.9, "Loud Highway Traffic & Legal Fear Delay Critical 108 Emergency Calls"),
        (9.1, target_dur - 0.1, "CodeZero Bypasses Under-Equipped Clinics → Direct to Apex Trauma (TPL-1)"),
    ]
    for t0, t1, txt in sub_specs:
        safe = txt.replace(":", "\\:").replace("'", "\\'")
        vf_parts.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontsize=24:fontcolor=white:"
            f"x=(w-text_w)/2:y=h-66:box=1:boxcolor=0x090F1D@0.88:boxborderw=14:"
            f"enable='between(t,{t0:.2f},{t1:.2f})'"
        )

    subprocess.run(
        [
            FFMPEG_EXE, "-y",
            "-i", str(blender_mp4),
            "-vf", ",".join(vf_parts),
            "-t", f"{target_dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-an", str(out_mp4),
        ],
        check=True,
        capture_output=True,
    )
    print(f"[BLENDER] Prepared subtitled 30 fps intro {out_mp4.name} ({target_dur:.2f}s)")


def synthesize_pyttsx3(text: str, out_path: Path) -> None:
    import pyttsx3

    wav_path = out_path.with_suffix(".wav")
    engine = pyttsx3.init()
    engine.setProperty("rate", 145)
    engine.save_to_file(text, str(wav_path))
    engine.runAndWait()
    subprocess.run([FFMPEG_EXE, "-y", "-i", str(wav_path), "-c:a", "libmp3lame", "-q:a", "2", str(out_path)], check=True, capture_output=True)
    wav_path.unlink(missing_ok=True)


async def build_narration() -> tuple[dict[str, float], Path]:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    beat_durs: dict[str, float] = {}
    padded_wavs: list[Path] = []
    use_edge = True
    total_words = 0

    for idx, (seg_id, text) in enumerate(SEGMENTS):
        total_words += len(text.split())
        mp3_path = AUDIO_DIR / f"{seg_id}.mp3"
        if use_edge:
            try:
                await synthesize_calm_tts(text, mp3_path)
            except Exception as exc:
                print(f"[TTS] edge-tts failed ({exc}); falling back to pyttsx3.")
                use_edge = False
                synthesize_pyttsx3(text, mp3_path)
        else:
            synthesize_pyttsx3(text, mp3_path)

        spoken = get_media_duration(mp3_path)
        # Keep Intro aligned to 14.0s Blender short & end card locked to ~7.0s
        if seg_id == "b1":
            slot = max(13.75, spoken + 0.35)
        elif seg_id == "b5":
            slot = max(7.0, spoken + 0.55)
        else:
            slot = spoken + 0.35
        beat_durs[seg_id] = round(slot, 3)

        wav_out = AUDIO_DIR / f"{seg_id}_pad.wav"
        subprocess.run(
            [
                FFMPEG_EXE, "-y", "-i", str(mp3_path),
                "-af", f"apad=pad_dur={max(0.05, slot - spoken):.3f}",
                "-t", f"{slot:.3f}",
                "-ar", "44100", "-ac", "2", str(wav_out),
            ],
            check=True,
            capture_output=True,
        )
        padded_wavs.append(wav_out)
        print(f"[TTS] {seg_id}: spoken={spoken:.2f}s -> slot={slot:.2f}s")

    concat_txt = AUDIO_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in padded_wavs), encoding="utf-8")
    voice_only = AUDIO_DIR / "narration_voice.m4a"
    subprocess.run(
        [FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "192k", str(voice_only)],
        check=True,
        capture_output=True,
    )
    full_audio = AUDIO_DIR / "narration_full.m4a"
    mix_voice_with_sound_design(voice_only, full_audio)
    total_dur = get_media_duration(full_audio)
    wpm = total_words / (total_dur / 60.0)
    print(f"[TTS] Broadcast narration + sound design ready: {total_dur:.2f}s ({total_words} words, ~{wpm:.0f} WPM)")
    return beat_durs, full_audio


def wait_for_http(url: str, label: str, timeout_s: float = 40.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if 200 <= resp.status < 400:
                    print(f"[BOOT] {label} ready at {url}")
                    return
        except Exception:
            pass
        time.sleep(0.4)
    raise TimeoutError(f"Timed out waiting for {label} at {url}")


def stop_process_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def start_servers() -> tuple[subprocess.Popen, subprocess.Popen]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-journal"):
        Path(str(DEMO_DB_PATH) + suffix).unlink(missing_ok=True)

    be_env = os.environ.copy()
    be_env["CODEZERO_DB_PATH"] = str(DEMO_DB_PATH)
    backend_proc = subprocess.Popen(
        [str(UVICORN_EXE), "app.main:app", "--host", "127.0.0.1", "--port", "8009"],
        cwd=str(BACKEND_DIR),
        env=be_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    fe_env = os.environ.copy()
    fe_env["CODEZERO_BACKEND"] = "http://127.0.0.1:8009"
    vite_bin = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    frontend_proc = subprocess.Popen(
        ["node", str(vite_bin), "--host", "127.0.0.1", "--port", "5179", "--strictPort", "--bypass-lock"],
        cwd=str(FRONTEND_DIR),
        env=fe_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_http("http://127.0.0.1:8009/api/health", "FastAPI Backend")
        wait_for_http("http://127.0.0.1:5179", "Vite Frontend")
    except Exception:
        stop_process_tree(frontend_proc)
        stop_process_tree(backend_proc)
        raise
    return backend_proc, frontend_proc


async def render_deterministic_html_clip(
    page,
    html_path: Path,
    out_mp4: Path,
    duration_sec: float,
    animate_sec: float | None = None,
) -> None:
    """Step window.renderAtTime(t) at exact 1/30s intervals and pipe frames to FFmpeg (zero frame drop)."""
    await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
    await page.wait_for_function("() => typeof window.renderAtTime === 'function'", timeout=15000)

    total_frames = int(round(duration_sec * FPS))
    anim_frames = int(round((animate_sec if animate_sec is not None else duration_sec) * FPS))
    anim_frames = min(anim_frames, total_frames)

    ff = subprocess.Popen(
        [
            FFMPEG_EXE, "-y",
            "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-r", str(FPS), str(out_mp4),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert ff.stdin is not None

    last_jpg: bytes = b""
    for f in range(total_frames):
        if f < anim_frames or not last_jpg:
            t = f / float(FPS)
            await page.evaluate("t => window.renderAtTime(t)", t)
            last_jpg = await page.screenshot(type="jpeg", quality=92)
        ff.stdin.write(last_jpg)

    ff.stdin.close()
    _, err = ff.communicate()
    if ff.returncode != 0:
        raise RuntimeError(f"FFmpeg pipe failed for {html_path.name}:\n{err.decode(errors='ignore')}")
    print(f"[3D/HTML] Rendered {out_mp4.name}: {total_frames} frames ({duration_sec:.2f}s @ {FPS} fps)")


def encode_still_pair_to_mp4(img_a: Path, img_b: Path, out_mp4: Path, total_dur: float, split_ratio: float = 0.45) -> None:
    """Create a smooth 30 fps clip from two crisp 1080p UI screenshots with a 0.6s crossfade."""
    fade = 0.60
    dur_a = max(2.0, round(total_dur * split_ratio + fade * 0.5, 3))
    dur_b = max(2.0, round(total_dur - dur_a + fade, 3))
    offset = round(dur_a - fade, 3)

    subprocess.run(
        [
            FFMPEG_EXE, "-y",
            "-loop", "1", "-t", f"{dur_a:.3f}", "-framerate", str(FPS), "-i", str(img_a),
            "-loop", "1", "-t", f"{dur_b:.3f}", "-framerate", str(FPS), "-i", str(img_b),
            "-filter_complex",
            f"[0:v]format=yuv420p,fps={FPS}[v0];[1:v]format=yuv420p,fps={FPS}[v1];"
            f"[v0][v1]xfade=transition=fade:duration={fade:.2f}:offset={offset:.3f},format=yuv420p[v]",
            "-map", "[v]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS),
            "-t", f"{total_dur:.3f}",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
    )
    print(f"[UI CLIP] Rendered {out_mp4.name}: {total_dur:.2f}s @ {FPS} fps")


async def capture_live_ui_shots(page) -> dict[str, Path]:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    shots: dict[str, Path] = {}

    await page.goto("http://127.0.0.1:5179", wait_until="networkidle")
    await page.get_by_text("Live Stream").first.wait_for(state="visible", timeout=15000)
    await page.evaluate(UI_OVERLAY_JS)

    async def snap(name: str) -> Path:
        p = SHOTS_DIR / f"{name}.png"
        await page.screenshot(path=str(p), type="png", animations="disabled", timeout=20000)
        shots[name] = p
        print(f"[SHOT] Captured {p.name}")
        return p

    # --- Beat 2: Golden-Hour Decision Hero Strip & 7/5 NH-48 Bypass ---
    await page.get_by_role("button", name="Demo Scenarios").click()
    await page.locator("button[data-preset='SCENARIO_1_NH48_TWO_WHEELER']").click()
    await page.get_by_text("Saveetha Medical College Apex Trauma Centre").first.wait_for(state="visible", timeout=10000)
    await asyncio.sleep(2.4)  # Let Esri dark map tiles + flyToBounds settle 100%
    await page.evaluate("t => window.__czDemo.caption(t)", CAPTIONS["b2"])
    await snap("b2_1")

    await page.evaluate("() => window.__czDemo.focusText('main li', 'CT available per hospital data')")
    await asyncio.sleep(0.25)
    await snap("b2_2")

    # --- Beat 3: 300-3400 Hz Speech-Clarity Gate (<35%) -> 1-Tap Visual Emergency Icons ---
    await page.evaluate("() => window.__czDemo.clear()")
    await page.evaluate("t => window.__czDemo.caption(t)", CAPTIONS["b3"])
    await page.locator("header button[aria-haspopup='menu']").click()
    await page.locator("button[data-preset='SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK']").click()
    await page.get_by_text("LOW SPEECH-BAND CLARITY").first.wait_for(state="visible", timeout=10000)
    await asyncio.sleep(1.8)
    await page.evaluate("() => window.__czDemo.focusText('main div', 'LOW SPEECH-BAND CLARITY')")
    await asyncio.sleep(0.25)
    await snap("b3_1")

    # Tap 1-Tap Visual Emergency Icons (Trauma / Bleeding + Unconscious) & dispatch
    await page.evaluate("() => window.__czDemo.clear()")
    await page.get_by_role("button", name="Trauma / Bleeding").click()
    await page.get_by_role("button", name="Unconscious").click()
    await asyncio.sleep(0.25)
    await page.get_by_role("button", name="Dispatch Visual Triage").click()
    await asyncio.sleep(1.2)
    await page.evaluate("() => window.__czDemo.focusText('main div', '1-Tap Visual Emergency Icons')")
    await asyncio.sleep(0.25)
    await snap("b3_2")

    # --- Beat 4: Bystander & ER Mobile Mirror Modal + Acknowledge & Lock Trauma Bay ---
    await page.evaluate("() => window.__czDemo.clear()")
    await page.locator("header button[aria-haspopup='menu']").click()
    await page.locator("button[data-preset='SCENARIO_1_NH48_TWO_WHEELER']").click()
    await page.get_by_text("Saveetha Medical College Apex Trauma Centre").first.wait_for(state="visible", timeout=10000)
    await asyncio.sleep(1.5)

    await page.locator("header").get_by_role("button", name="Bystander & ER View").click()
    await page.get_by_text("Good Samaritan Intake Receipt").first.wait_for(state="visible", timeout=10000)
    await page.evaluate("t => window.__czDemo.caption(t)", CAPTIONS["b4"])
    await asyncio.sleep(0.5)
    await snap("b4_1")

    await page.get_by_role("button", name="Acknowledge & Lock Trauma Bay").click()
    await page.get_by_text("Bay locked").first.wait_for(state="visible", timeout=5000)
    await asyncio.sleep(0.4)
    await snap("b4_2")

    return shots


def assemble_final_mp4(clips: list[tuple[Path, float]], audio_path: Path, out_mp4: Path) -> None:
    """Crossfade all 5 beat clips at constant 30 fps and mux with calm AAC stereo narration."""
    inputs: list[str] = []
    for clip_path, _ in clips:
        inputs.extend(["-i", str(clip_path)])
    inputs.extend(["-i", str(audio_path)])

    filter_parts: list[str] = []
    for i in range(len(clips)):
        filter_parts.append(f"[{i}:v]fps={FPS},format=yuv420p,setpts=PTS-STARTPTS[v{i}]")

    prev = "v0"
    running_dur = clips[0][1]
    for i in range(1, len(clips)):
        offset = round(running_dur - XFADE_SEC, 3)
        out_label = f"vx{i}"
        filter_parts.append(
            f"[{prev}][v{i}]xfade=transition=fade:duration={XFADE_SEC:.2f}:offset={offset:.3f}[{out_label}]"
        )
        prev = out_label
        running_dur = running_dur + clips[i][1] - XFADE_SEC

    filter_parts.append(f"[{prev}]format=yuv420p[vfinal]")
    audio_idx = len(clips)

    subprocess.run(
        [
            FFMPEG_EXE, "-y",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vfinal]",
            "-map", f"{audio_idx}:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
    )


def verify_final_mp4(output_mp4: Path) -> None:
    proc = subprocess.run([FFMPEG_EXE, "-i", str(output_mp4)], capture_output=True, text=True, check=False)
    info = proc.stderr
    dur = get_media_duration(output_mp4)
    size_mb = output_mp4.stat().st_size / (1024 * 1024)
    vid_line = re.search(r"Video:.*", info)
    aud_line = re.search(r"Audio:.*", info)

    assert "1920x1080" in info, f"Not 1920x1080:\n{info}"
    assert "30 fps" in info, f"Not 30 fps:\n{info}"
    assert "aac" in info.lower() and "stereo" in info.lower(), f"Missing AAC stereo audio:\n{info}"
    assert 55.0 <= dur < 105.0, f"Duration {dur:.2f}s outside [55s, 105s)!"

    print("\n============================================================================")
    print("  CODEZERO CINEMATIC 30 FPS DEMO VIDEO VERIFIED")
    print(f"  Output   : {output_mp4}")
    print(f"  Duration : {dur:.2f} s ({int(dur // 60)}:{dur % 60:05.2f})  [< 120.00 s]")
    print(f"  Video    : {vid_line.group(0) if vid_line else '1920x1080 30fps'}")
    print(f"  Audio    : {aud_line.group(0) if aud_line else 'AAC stereo'}")
    print(f"  Size     : {size_mb:.2f} MB")
    print("============================================================================")


async def async_main() -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR, ignore_errors=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    beat_durs, full_audio = await build_narration()
    # Add XFADE_SEC compensation to beats 2..5 so audio beats line up cleanly across 0.5s crossfades
    clip_durs = {
        "b1": round(beat_durs["b1"] + XFADE_SEC * 0.5, 3),
        "b2": round(beat_durs["b2"] + XFADE_SEC, 3),
        "b3": round(beat_durs["b3"] + XFADE_SEC, 3),
        "b4": round(beat_durs["b4"] + XFADE_SEC, 3),
        "b5": round(beat_durs["b5"] + XFADE_SEC * 0.5, 3),
    }

    seg_b1 = WORK_DIR / "seg_b1.mp4"
    seg_b2 = WORK_DIR / "seg_b2.mp4"
    seg_b3 = WORK_DIR / "seg_b3.mp4"
    seg_b4 = WORK_DIR / "seg_b4.mp4"
    seg_b5 = WORK_DIR / "seg_b5.mp4"

    backend_proc, frontend_proc = start_servers()
    try:
        async with async_playwright() as p:
            # 1. Dedicated SwiftShader WebGL browser for deterministic 30 fps 3D Three.js intro
            gl_browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                ],
            )
            gl_ctx = await gl_browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            gl_page = await gl_ctx.new_page()
            await render_deterministic_html_clip(gl_page, INTRO_HTML, seg_b1, clip_durs["b1"])
            await gl_ctx.close()
            await gl_browser.close()

            # 2. Clean standard Chromium for live upgraded CodeZero UI + animated Impact Outro
            ui_browser = await p.chromium.launch(headless=True)
            ui_ctx = await ui_browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            ui_page = await ui_ctx.new_page()

            shots = await capture_live_ui_shots(ui_page)
            await render_deterministic_html_clip(ui_page, OUTRO_HTML, seg_b5, clip_durs["b5"], animate_sec=4.0)

            await ui_ctx.close()
            await ui_browser.close()
    finally:
        stop_process_tree(frontend_proc)
        stop_process_tree(backend_proc)

    # Encode crisp 30 fps UI beats with smooth internal crossfades
    encode_still_pair_to_mp4(shots["b2_1"], shots["b2_2"], seg_b2, clip_durs["b2"], split_ratio=0.45)
    encode_still_pair_to_mp4(shots["b3_1"], shots["b3_2"], seg_b3, clip_durs["b3"], split_ratio=0.22)
    encode_still_pair_to_mp4(shots["b4_1"], shots["b4_2"], seg_b4, clip_durs["b4"], split_ratio=0.52)

    assemble_final_mp4(
        [
            (seg_b1, clip_durs["b1"]),
            (seg_b2, clip_durs["b2"]),
            (seg_b3, clip_durs["b3"]),
            (seg_b4, clip_durs["b4"]),
            (seg_b5, clip_durs["b5"]),
        ],
        full_audio,
        FINAL_VIDEO_PATH,
    )
    verify_final_mp4(FINAL_VIDEO_PATH)


async def splice_intro_only() -> None:
    """Re-render only seg_b1.mp4 from intro_3d.html and splice with existing Beats 2-5 + narration."""
    seg_b1 = WORK_DIR / "seg_b1.mp4"
    seg_b2 = WORK_DIR / "seg_b2.mp4"
    seg_b3 = WORK_DIR / "seg_b3.mp4"
    seg_b4 = WORK_DIR / "seg_b4.mp4"
    seg_b5 = WORK_DIR / "seg_b5.mp4"
    full_audio = AUDIO_DIR / "narration_full.m4a"
    b1_wav = AUDIO_DIR / "b1_pad.wav"

    for req in (seg_b2, seg_b3, seg_b4, seg_b5, full_audio, b1_wav):
        if not req.exists():
            raise FileNotFoundError(f"Missing cached segment {req}; run without --intro-only first.")

    b1_dur = round(get_media_duration(b1_wav) + XFADE_SEC * 0.5, 3)
    d2 = get_media_duration(seg_b2)
    d3 = get_media_duration(seg_b3)
    d4 = get_media_duration(seg_b4)
    d5 = get_media_duration(seg_b5)

    async with async_playwright() as p:
        gl_browser = await p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
        )
        gl_ctx = await gl_browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        gl_page = await gl_ctx.new_page()
        await render_deterministic_html_clip(gl_page, INTRO_HTML, seg_b1, b1_dur)
        await gl_ctx.close()
        await gl_browser.close()

    assemble_final_mp4(
        [(seg_b1, b1_dur), (seg_b2, d2), (seg_b3, d3), (seg_b4, d4), (seg_b5, d5)],
        full_audio,
        FINAL_VIDEO_PATH,
    )
    verify_final_mp4(FINAL_VIDEO_PATH)


async def splice_blender_pipeline() -> None:
    """Synthesize tightened Andrew VO + sound design, capture updated Dual-Mode UI, and splice with intro_blender.mp4."""
    if not INTRO_BLENDER_MP4.exists():
        raise FileNotFoundError(f"Missing {INTRO_BLENDER_MP4}. Run Blender render_intro.py first.")

    beat_durs, full_audio = await build_narration()
    clip_durs = {
        "b1": round(beat_durs["b1"] + XFADE_SEC * 0.5, 3),
        "b2": round(beat_durs["b2"] + XFADE_SEC, 3),
        "b3": round(beat_durs["b3"] + XFADE_SEC, 3),
        "b4": round(beat_durs["b4"] + XFADE_SEC, 3),
        "b5": round(beat_durs["b5"] + XFADE_SEC * 0.5, 3),
    }

    seg_b1 = WORK_DIR / "seg_b1.mp4"
    seg_b2 = WORK_DIR / "seg_b2.mp4"
    seg_b3 = WORK_DIR / "seg_b3.mp4"
    seg_b4 = WORK_DIR / "seg_b4.mp4"
    seg_b5 = WORK_DIR / "seg_b5.mp4"

    prepare_blender_intro_segment(INTRO_BLENDER_MP4, seg_b1, clip_durs["b1"])

    # Capture fresh live UI shots (with new 300-3400 Hz Speech-Clarity Gate + 1-Tap Visual Icons) + 7s anonymous outro
    backend_proc, frontend_proc = start_servers()
    try:
        async with async_playwright() as p:
            ui_browser = await p.chromium.launch(headless=True)
            ui_ctx = await ui_browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            ui_page = await ui_ctx.new_page()
            shots = await capture_live_ui_shots(ui_page)
            await render_deterministic_html_clip(ui_page, OUTRO_HTML, seg_b5, clip_durs["b5"], animate_sec=2.4)
            await ui_ctx.close()
            await ui_browser.close()
    finally:
        stop_process_tree(frontend_proc)
        stop_process_tree(backend_proc)

    encode_still_pair_to_mp4(shots["b2_1"], shots["b2_2"], seg_b2, clip_durs["b2"], split_ratio=0.45)
    encode_still_pair_to_mp4(shots["b3_1"], shots["b3_2"], seg_b3, clip_durs["b3"], split_ratio=0.52)
    encode_still_pair_to_mp4(shots["b4_1"], shots["b4_2"], seg_b4, clip_durs["b4"], split_ratio=0.52)

    assemble_final_mp4(
        [
            (seg_b1, clip_durs["b1"]),
            (seg_b2, clip_durs["b2"]),
            (seg_b3, clip_durs["b3"]),
            (seg_b4, clip_durs["b4"]),
            (seg_b5, clip_durs["b5"]),
        ],
        full_audio,
        FINAL_VIDEO_PATH,
    )
    verify_final_mp4(FINAL_VIDEO_PATH)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    if "--splice-blender" in sys.argv:
        asyncio.run(splice_blender_pipeline())
    elif "--intro-only" in sys.argv:
        asyncio.run(splice_intro_only())
    else:
        asyncio.run(async_main())
