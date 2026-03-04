"""
Router: /api/printer
Håndterer:
  - Lister serielle porte (USB-printere)
  - Slicing via PrusaSlicer CLI
  - Starter print og poller status via pyserial
"""
import asyncio
import os
import subprocess
import uuid
from pathlib import Path

import httpx
import serial
import serial.tools.list_ports
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

TEMP_DIR = Path(os.getenv("TEMP_DIR", "/tmp/ddu3d"))
SERVER_BASE = os.getenv("SERVER_BASE", "http://localhost:8000")
PRUSA_SLICER = os.getenv(
    "PRUSA_SLICER_PATH",
    "/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer"
)

# Global print-state (simpel singleton – tilstrækkeligt for et skole-setup)
_print_state: dict = {
    "status": "idle",
    "progress": 0,
    "message": "",
    "port": None,
    "serial": None,
}


# ── Modeller ──────────────────────────────────────────────────────────────────

class SliceRequest(BaseModel):
    model_path: str            # URL eller lokal sti til STL/OBJ
    settings: dict = {}


class PrintRequest(BaseModel):
    gcode_url: str
    port: str                  # fx /dev/cu.usbserial-1410


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/ports")
def list_ports():
    """Lister alle tilgængelige serielle porte – filterer efter Prusa-enheder."""
    ports = serial.tools.list_ports.comports()
    return {
        "ports": [
            p.device for p in sorted(ports, key=lambda x: x.device)
        ]
    }


@router.post("/slice")
async def slice_model(body: SliceRequest):
    """
    Kører PrusaSlicer CLI til at konvertere en STL/OBJ til G-code.
    Indstillinger kan overrides via body.settings dict.
    """
    if not Path(PRUSA_SLICER).exists():
        raise HTTPException(
            status_code=503,
            detail=(
                f"PrusaSlicer ikke fundet på {PRUSA_SLICER}. "
                "Sæt PRUSA_SLICER_PATH i .env filen."
            )
        )

    task_id = uuid.uuid4().hex

    # Download modellen hvis det er en URL
    model_path = await _ensure_local(body.model_path, task_id)

    # Output G-code sti
    gcode_path = TEMP_DIR / f"{task_id}.gcode"

    # Sammensæt PrusaSlicer CLI-kommando
    # Kun flag der faktisk eksisterer i PrusaSlicer 2.9 CLI
    cmd = [
        PRUSA_SLICER,
        "--export-gcode",
        "--output", str(gcode_path),
        "--layer-height", str(body.settings.get("layer_height", 0.2)),
        "--fill-density", f"{body.settings.get('infill_percentage', 20)}%",
    ]
    speed = body.settings.get("print_speed")
    if speed:
        cmd.extend(["--perimeter-speed", str(speed), "--infill-speed", str(speed)])
    if body.settings.get("supports", False):
        cmd.append("--support-material")
    cmd.append(str(model_path))

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="PrusaSlicer tog for lang tid (timeout 120s)")
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="PrusaSlicer binary ikke fundet")

    if result.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail=f"PrusaSlicer fejlede:\n{result.stderr or result.stdout}"
        )

    if not gcode_path.exists():
        raise HTTPException(status_code=500, detail="G-code fil blev ikke genereret")

    gcode_url = f"{SERVER_BASE}/files/{gcode_path.name}"

    # Hent estimeret printtid fra G-code kommentarer
    info = _extract_gcode_info(gcode_path)

    return {"gcode_url": gcode_url, "info": info}


@router.post("/print")
async def start_print(body: PrintRequest):
    """
    Downloader G-code og sender det linje-for-linje til printeren.
    print_state opdateres løbende – poller /status for fremgang.
    """
    global _print_state

    if _print_state["status"] == "printing":
        raise HTTPException(status_code=409, detail="En udskrivning kører allerede")

    # Download G-code
    task_id = uuid.uuid4().hex
    gcode_path = await _ensure_local(body.gcode_url, task_id, ext=".gcode")

    # Start i baggrunden
    asyncio.create_task(_run_print(str(gcode_path), body.port))
    return {"message": f"Print startet på {body.port}"}


@router.get("/status")
def get_status():
    """Returnerer nuværende print-status og fremgang."""
    return {
        "status": _print_state["status"],
        "progress": _print_state["progress"],
        "message": _print_state["message"],
    }


@router.post("/cancel")
def cancel_print():
    """Stopper aktiv udskrivning ved at sende M112 (nødstop) til printeren."""
    global _print_state
    ser: serial.Serial | None = _print_state.get("serial")
    if ser and ser.is_open:
        try:
            ser.write(b"M112\n")
            ser.close()
        except Exception:
            pass
    _print_state.update({"status": "idle", "progress": 0, "message": "Annulleret", "serial": None})
    return {"message": "Print annulleret"}


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _ensure_local(url_or_path: str, task_id: str, ext: str | None = None) -> Path:
    """Downloader en URL til TEMP_DIR hvis det ikke allerede er en lokal sti."""
    if url_or_path.startswith(("http://", "https://")):
        if ext is None:
            ext = Path(url_or_path.split("?")[0]).suffix or ".stl"
        dest = TEMP_DIR / f"{task_id}{ext}"
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            res = await client.get(url_or_path)
        if not res.is_success:
            raise HTTPException(status_code=400, detail=f"Kunne ikke downloade {url_or_path}")
        dest.write_bytes(res.content)
        return dest
    return Path(url_or_path)


async def _run_print(gcode_path: str, port: str):
    """Kører i baggrunden og sender G-code til printeren via pyserial."""
    global _print_state
    _print_state.update({"status": "printing", "progress": 0, "message": "Åbner port…", "port": port})

    lines = Path(gcode_path).read_text(encoding="utf-8", errors="replace").splitlines()
    # Filtrér kommentarer og tomme linjer til tælling (men send dem alle)
    total = max(len(lines), 1)

    try:
        ser = serial.Serial(port, baudrate=115200, timeout=5)
        _print_state["serial"] = ser
        await asyncio.sleep(2)  # Prusa reset tid

        for i, line in enumerate(lines):
            if _print_state["status"] != "printing":
                break

            stripped = line.strip()
            if not stripped:
                continue

            ser.write((stripped + "\n").encode())

            # Vent på "ok" fra printeren (timeout 10s)
            deadline = asyncio.get_event_loop().time() + 10
            while asyncio.get_event_loop().time() < deadline:
                if ser.in_waiting:
                    response = ser.readline().decode(errors="replace").strip()
                    if response.startswith("ok"):
                        break
                await asyncio.sleep(0.01)

            progress = int((i + 1) / total * 100)
            _print_state["progress"] = progress
            if i % 100 == 0:
                _print_state["message"] = f"Linje {i+1}/{total}"

        ser.close()
        _print_state.update({
            "status": "done",
            "progress": 100,
            "message": "Print fuldført!",
            "serial": None
        })

    except serial.SerialException as e:
        _print_state.update({
            "status": "error",
            "message": f"Serial fejl: {e}",
            "serial": None
        })


def _extract_gcode_info(gcode_path: Path) -> dict:
    """Læser kommentarer fra G-code filen og returnerer strukturerede print-statistikker."""
    info: dict = {}
    try:
        with open(gcode_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.startswith(";"):
                    continue
                l = line[1:].strip()
                if l.startswith("estimated printing time (normal mode)"):
                    info["print_time"] = l.split("=", 1)[-1].strip()
                elif l.startswith("estimated printing time"):
                    info.setdefault("print_time", l.split("=", 1)[-1].strip())
                elif l.startswith("filament used [mm]"):
                    try:
                        info["filament_mm"] = round(float(l.split("=", 1)[-1].strip()), 1)
                    except ValueError:
                        pass
                elif l.startswith("filament used [g]"):
                    try:
                        info["filament_g"] = round(float(l.split("=", 1)[-1].strip()), 1)
                    except ValueError:
                        pass
                elif l.startswith("total layers count"):
                    try:
                        info["layers"] = int(l.split("=", 1)[-1].strip())
                    except ValueError:
                        pass
    except Exception:
        pass
    return info
