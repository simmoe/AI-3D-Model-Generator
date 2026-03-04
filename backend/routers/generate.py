"""
Router: /api/generate
Bruger Replicate (TripoSR) til image-to-3D generering og OpenAI til prompt-forfining.

Pipeline:
  Trin 2: Skitse → TripoSR → 3D model
  Trin 3: Forfin via DALL-E 3 (genererer nyt referencebillede) → TripoSR → ny 3D model
"""
import os
import uuid
import logging
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException

logger = logging.getLogger("ddu3d")
from openai import OpenAI, BadRequestError, RateLimitError
from pydantic import BaseModel

router = APIRouter()

REPLICATE_API_KEY = os.getenv("REPLICATE_API_KEY", "")
OPENAI_API_KEY    = os.getenv("OPENAI_API_KEY", "")
GEMINI_API_KEY    = os.getenv("GEMINI_API_KEY", "")
TEMP_DIR          = Path(os.getenv("TEMP_DIR", "/tmp/ddu3d"))
SERVER_BASE       = os.getenv("SERVER_BASE", "http://localhost:8000")

# nano-banana-pro (Google Gemini 3 Pro via Replicate) — primaer renderer til Trin 2.
# Understoetter image_input (skitse som reference) + tekstprompt. Bedre reasoning end banana-2.
# Bruger model-baseret endpoint: /v1/models/google/nano-banana-pro/predictions
# Se https://replicate.com/google/nano-banana-pro

# FLUX-dev — fallback hvis andet fejler
FLUX_VERSION = os.getenv(
    "FLUX_VERSION",
    "6e4a938f85952bdabcc15aa329178c4d681c52bf25a0342403287dc26944661d"
)

TRELLIS_VERSION = os.getenv(
    "TRELLIS_VERSION",
    "e8f6c45206993f297372f5436b90350817bd9b4a0d52d2a76df50c1c8afa2b3c"
)

REPLICATE_BASE = "https://api.replicate.com/v1"

openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# In-memory task store: task_id → { replicate_id, original_image_b64, ... }
_tasks: dict = {}


def _translate_to_english(text: str) -> str:
    """Oversaetter tekst til engelsk via GPT-4o-mini. Fejler stille og returnerer original."""
    if not openai_client or not text.strip():
        return text
    # Hurtig test: hvis teksten kun indeholder ASCII er den sandsynligvis allerede engelsk
    try:
        text.encode('ascii')
        return text
    except UnicodeEncodeError:
        pass  # Indeholder non-ASCII tegn, koenr vaere dansk
    try:
        res = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Translate the following text to English. Return ONLY the translation, nothing else. If the text is already in English, return it unchanged."},
                {"role": "user", "content": text},
            ],
            max_tokens=300,
            temperature=0.1,
        )
        return res.choices[0].message.content.strip() or text
    except Exception:
        return text


# ── Modeller ──────────────────────────────────────────────────────────────────

class ImageTo3DRequest(BaseModel):
    image_base64: str          # base64 PNG/JPG uden data:-prefix
    prompt: str = ""           # valgfri beskrivelse


class RefineRequest(BaseModel):
    task_id: str               # eksisterende task_id med original-billedet
    prompt: str                # brugerens forfining-prompt


class EnhancePromptRequest(BaseModel):
    sketch_context: str        # den originale prompt fra trin 1
    user_prompt: str           # brugerens forfining-prompt


class EnhanceDesignRequest(BaseModel):
    user_prompt: str           # elevens nuvaerende designbeskrivelse
    has_sketch: bool = False   # om der er en skitse tilknyttet


class TweakReferenceRequest(BaseModel):
    existing_image_b64: str    # det allerede renderede billede (base64, uden data:-prefix)
    tweak_prompt: str          # hvad brugeren vil aendre
    original_prompt: str = ""  # den originale produktbeskrivelse


# ── Helpers ───────────────────────────────────────────────────────────────────

def _replicate_headers() -> dict:
    if not REPLICATE_API_KEY:
        raise HTTPException(status_code=503, detail="REPLICATE_API_KEY ikke sat i .env")
    return {
        "Authorization": f"Bearer {REPLICATE_API_KEY}",
        "Content-Type": "application/json",
        "Prefer": "respond-async",
    }


async def _start_trellis(image_b64: str) -> str:
    """Uploader billede til Replicate Files API og starter TRELLIS prediction. Returnerer prediction_id."""
    import base64 as _b64
    raw = _b64.b64decode(image_b64)
    mime = "image/jpeg" if raw[:3] == b'\xff\xd8\xff' else "image/png"
    ext = "jpg" if mime == "image/jpeg" else "png"

    # Upload til Replicate Files API — Replicate-modeller kan tilgå disse URLs
    async with httpx.AsyncClient(timeout=30) as client:
        upload_res = await client.post(
            f"{REPLICATE_BASE}/files",
            headers={"Authorization": f"Bearer {REPLICATE_API_KEY}"},
            files={"content": (f"input.{ext}", raw, mime)},
        )
    if not upload_res.is_success:
        raise HTTPException(status_code=upload_res.status_code, detail=f"Files API fejl: {upload_res.text}")
    img_url = upload_res.json()["urls"]["get"]

    payload = {
        "version": TRELLIS_VERSION,
        "input": {
            "images": [img_url],
            "generate_model": True,
            "generate_color": True,
            "texture_size": 1024,
            "mesh_simplify": 0.95,
            "ss_sampling_steps": 12,
            "slat_sampling_steps": 12,
        },
    }

    import asyncio as _asyncio
    # Retry op til 5 gange ved 429 rate-limit (Replicate kræver >$5 kredit for højere limit)
    for attempt in range(5):
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(
                f"{REPLICATE_BASE}/predictions",
                json=payload,
                headers=_replicate_headers(),
            )
        if res.status_code == 429:
            retry_after = res.json().get("retry_after", 10)
            await _asyncio.sleep(float(retry_after) + 1)
            continue
        break

    if not res.is_success:
        raise HTTPException(status_code=res.status_code, detail=f"TRELLIS fejl: {res.text}")

    return res.json()["id"]


def _map_status(replicate_status: str, output) -> tuple[str, int]:
    """Konverterer Replicate-status til frontend-kompatibel status + progress."""
    match replicate_status:
        case "starting":
            return "pending", 10
        case "processing":
            return "processing", 55
        case "succeeded":
            return "succeeded", 100
        case "failed" | "canceled":
            return "failed", 0
        case _:
            return "pending", 5


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/render-reference")
async def render_reference(body: ImageTo3DRequest):
    """
    Trin 2: Bruger nano-banana-2 (Google Imagen via Replicate) som primær renderer.
    Skitsen uploades som reference-billede. Fallback: FLUX-dev.
    """
    import base64 as _base64
    import asyncio

    # M5StickC Plus kendte mål bruges som proportions-anker
    m5_anchor = (
        "The design contains an M5StickC Plus module (exact dimensions: 48.2mm wide x 25.5mm tall x 13.7mm deep). "
        "Use these known real-world dimensions as a proportional anchor to infer and correctly scale ALL other parts of the object. "
    )

    # Detektor: er dette et teknisk produkt (enclosure/housing) eller et simpelt objekt (skaal, vase, figur)?
    # Tekniske noegleord aktiverer skruehuller, snap-fits osv. Simple objekter faar ren form.
    user_desc = (body.prompt or "").lower()
    _tech_keywords = [
        "enclosure", "housing", "case", "holder", "mount", "bracket",
        "controller", "sensor", "m5stick", "m5", "arduino", "esp32",
        "elektronik", "electronic", "pcb", "battery", "batteri",
        "knap", "button", "display", "led", "motor", "servo",
        "kabinet", "boks", "box", "dock", "station", "stand",
    ]
    is_technical = any(kw in user_desc for kw in _tech_keywords)

    # Byg prompt adaptivt ud fra objekttype
    if is_technical:
        geometry_section = (
            "INCLUDE functional 3D-print geometry where appropriate for this type of enclosure: "
            "screw holes, ventilation slots, snap-fit tabs, mounting bosses, "
            "recessed lids, living hinges, chamfered edges, ribbed surfaces, "
            "alignment pins, and structural ribs. "
        )
        exclude_section = (
            "STRICTLY EXCLUDE all of the following: "
            "screens, displays, OLED panels, LCDs, buttons, LEDs, indicator lights, "
            "cables, wires, cords, connectors, USB ports, charging ports, antennas, "
            "logos, labels, text, stickers, brand markings, rubber gaskets, metal parts, "
            "glass surfaces, transparent windows, PCBs, circuit boards, batteries. "
        )
        object_framing = (
            "The object must look like a finished 3D-printed plastic housing or enclosure -- "
            "designed for single-material FDM printing (one colour, one plastic). "
        )
    else:
        geometry_section = (
            "The object should have clean, smooth geometry appropriate for its function. "
            "Add subtle chamfers or fillets on edges where it makes the form look refined. "
            "Do NOT add screw holes, ventilation slots, snap-fit tabs, mounting bosses, or other "
            "technical features unless they are clearly part of the design intent. "
        )
        exclude_section = (
            "EXCLUDE: logos, labels, text, stickers, brand markings, electronics, wires, screens. "
        )
        object_framing = (
            "The object is a 3D-printed item made from a single material (PLA plastic). "
            "It should look like a clean, well-designed physical object -- not an engineering enclosure. "
        )

    render_prompt = (
        # -- Kontekst
        "This image will be used as a reference for AI-based 3D reconstruction and FDM 3D printing. "
        + object_framing
        + exclude_section
        + geometry_section

        # -- Materiale og overfladebehandling
        + "Material appearance: uniform matte PLA or ABS plastic in a neutral light grey or white. "
        "Visible layer lines are acceptable -- they reinforce the 3D-printed aesthetic. "
        "No metallic, transparent, rubber or multi-colour finishes. "

        # -- Kameraopsaetning og komposition
        "Pure white background, bright even diffuse studio lighting, zero shadows. "
        "Single object, single angle: slight 3/4 front-top isometric view. "
        "Object CLOSED and ASSEMBLED -- no exploded views, no cross-sections. "
        "Centered in frame, floating slightly above ground. "
        "ONE object only -- do NOT show multiple views or copies in the same image. "

        + (m5_anchor if body.prompt and "m5" in user_desc else "")
        + (f"The object to render is: {_translate_to_english(body.prompt)}. " if body.prompt else "")

        # -- Kvalitetskrav
        + "Clean, hard-surface silhouette with no loose fragments or floating parts. "
        "Photorealistic render, high detail, dimensionally plausible proportions."
    )

    # ── Primaer: nano-banana-pro (Gemini 3 Pro via Replicate) ───────────────
    # Model-baseret endpoint (IKKE version-baseret som banana-2).
    # Prefer: wait=60 er max tilladt af Replicate.
    nano_error = ""
    try:
        nano_input: dict = {
            "prompt": render_prompt,
            "aspect_ratio": "1:1",
            "output_format": "jpg",
            "resolution": "1K",
            "safety_filter_level": "block_only_high",
        }

        if body.image_base64:
            img_bytes = _base64.b64decode(body.image_base64)
            mime = "image/jpeg" if img_bytes[:3] == b'\xff\xd8\xff' else "image/png"
            data_uri = f"data:{mime};base64,{body.image_base64}"
            nano_input["image_input"] = [data_uri]
            logger.info("[nano-pro] render-reference — sender med skitse-reference")
        else:
            logger.info("[nano-pro] render-reference — sender UDEN skitse-reference")

        # Model-baseret endpoint: /v1/models/{owner}/{name}/predictions
        payload = {"input": nano_input}
        endpoint = f"{REPLICATE_BASE}/models/google/nano-banana-pro/predictions"
        headers_nb = {**_replicate_headers(), "Prefer": "wait=60"}

        logger.info("[nano-pro] render-reference — POST %s", endpoint)
        async with httpx.AsyncClient(timeout=65) as client:
            nb_res = await client.post(endpoint, json=payload, headers=headers_nb)

        if not nb_res.is_success:
            err_text = nb_res.text[:300]
            logger.error("[nano-pro] render-reference — HTTP %d: %s", nb_res.status_code, err_text)
            raise Exception(f"HTTP {nb_res.status_code}: {err_text}")

        nb_data = nb_res.json()
        logger.info("[nano-pro] render-reference — svar: status=%s, id=%s", nb_data.get("status"), nb_data.get("id"))

        # Poll hvis ikke faerdig
        if nb_data.get("status") != "succeeded":
            pred_id = nb_data.get("id")
            if not pred_id:
                raise Exception("Intet prediction id returneret")
            logger.info("[nano-pro] render-reference — poller prediction %s...", pred_id)
            async with httpx.AsyncClient(timeout=60) as client:
                for poll_i in range(30):
                    poll = await client.get(f"{REPLICATE_BASE}/predictions/{pred_id}", headers=_replicate_headers())
                    pdata = poll.json()
                    status = pdata.get("status")
                    if poll_i % 5 == 0 or status in ("succeeded", "failed", "canceled"):
                        logger.info("[nano-pro] render-reference — poll %d: status=%s", poll_i + 1, status)
                    if status == "succeeded":
                        nb_data = pdata
                        break
                    elif status in ("failed", "canceled"):
                        err_detail = pdata.get("error") or "ukendt fejl"
                        logger.error("[nano-pro] render-reference — FEJLEDE: %s", err_detail[:300])
                        raise Exception(f"nano-banana-pro fejlede: {err_detail}")
                    await asyncio.sleep(2)
                else:
                    logger.error("[nano-pro] render-reference — TIMEOUT efter 60s polling")
                    raise Exception("Timeout: nano-banana-pro svarede ikke inden for 60 sekunder")

        # Hent output
        nb_raw = nb_data.get("output")
        nb_url = nb_raw if isinstance(nb_raw, str) else (nb_raw[0] if nb_raw else None)
        if not nb_url or not nb_url.startswith("http"):
            raise Exception(f"Ingen gyldig URL i output: {nb_raw!r}")

        logger.info("[nano-pro] render-reference — downloader billede fra %s...", nb_url[:80])
        async with httpx.AsyncClient(timeout=30) as client:
            img_res = await client.get(nb_url)
        raw_bytes = img_res.content
        rendered_b64 = _base64.b64encode(raw_bytes).decode()
        mime = "image/jpeg" if raw_bytes[:3] == b'\xff\xd8\xff' else "image/png"
        logger.info("[nano-pro] render-reference — OK! %d bytes, %s", len(raw_bytes), mime)
        return {"rendered_image_b64": rendered_b64, "revised_prompt": render_prompt, "model": "nano-banana-pro", "mime": mime}

    except Exception as e:
        nano_error = str(e)
        logger.warning("[nano-pro] render-reference — FALLBACK: %s", nano_error[:300])

    # ── Fallback: FLUX-dev med den samme detaljerede prompt ──────────────────
    # Samme kvalitetsprompt som nano-banana, så output er mest muligt brugbart.
    image_data_uri = f"data:image/png;base64,{body.image_base64}" if body.image_base64 else None

    flux_input: dict = {
        "prompt": render_prompt,
        "aspect_ratio": "1:1",
        "output_format": "png",
        "output_quality": 95,
        "num_outputs": 1,
        "num_inference_steps": 28,
        "go_fast": True,
    }
    if image_data_uri:
        flux_input["image"] = image_data_uri
        flux_input["prompt_strength"] = 0.75

    payload = {"version": FLUX_VERSION, "input": flux_input}
    headers_flux = {**_replicate_headers(), "Prefer": "wait=55"}

    async with httpx.AsyncClient(timeout=60) as client:
        res = await client.post(f"{REPLICATE_BASE}/predictions", json=payload, headers=headers_flux)

    if not res.is_success:
        raise HTTPException(status_code=res.status_code, detail=f"FLUX fejl: {res.text}")

    data = res.json()

    if data.get("status") != "succeeded":
        pred_id = data.get("id")
        if not pred_id:
            raise HTTPException(status_code=500, detail="FLUX returnerede ikke et prediction id")
        async with httpx.AsyncClient(timeout=30) as client:
            for _ in range(20):
                poll = await client.get(
                    f"{REPLICATE_BASE}/predictions/{pred_id}",
                    headers=_replicate_headers(),
                )
                pdata = poll.json()
                if pdata.get("status") == "succeeded":
                    data = pdata
                    break
                elif pdata.get("status") in ("failed", "canceled"):
                    raise HTTPException(status_code=500, detail="FLUX generering mislykkedes")
                await asyncio.sleep(2)

    output = data.get("output") or []
    image_url = output[0] if output else None
    if not image_url:
        raise HTTPException(status_code=500, detail="FLUX returnerede intet billede")

    async with httpx.AsyncClient(timeout=30) as client:
        img_res = await client.get(image_url)
    if not img_res.is_success:
        raise HTTPException(status_code=500, detail="Kunne ikke hente genereret billede")

    rendered_b64 = _base64.b64encode(img_res.content).decode()
    logger.info("FLUX-dev fallback lykkedes, billedstorrelse: %d bytes", len(img_res.content))
    return {
        "rendered_image_b64": rendered_b64,
        "revised_prompt": render_prompt,
        "model": "flux-dev",
        "nano_error": nano_error[:200],
        "mime": "image/png",
    }


@router.post("/tweak-reference")
async def tweak_reference(body: TweakReferenceRequest):
    """
    Justerer et eksisterende referencebillede med en lille aendring.
    Bruger det renderede billede som staerk visuel reference (lav prompt_strength)
    saa FLUX bevarer det meste af designet og kun tilfoej/aendrer det brugeren beder om.
    """
    import base64 as _base64
    import asyncio

    if not REPLICATE_API_KEY:
        raise HTTPException(status_code=503, detail="REPLICATE_API_KEY ikke konfigureret")

    # Oversaet brugerens justering til engelsk saa den ikke forstyrrer FLUX-prompten
    tweak_en = _translate_to_english(body.tweak_prompt)
    original_en = _translate_to_english(body.original_prompt) if body.original_prompt else ""

    tweak_prompt = (
        f"This is a 3D-printed object. Apply this specific modification to it: {tweak_en}. "
        "Keep the same overall shape, material (matte light grey PLA plastic), camera angle "
        "(3/4 isometric view), white background, and lighting. "
        "The modification MUST be clearly visible in the result. "
        + (f"The object is: {original_en}. " if original_en else "")
        + "Photorealistic render, high detail, single object, no text, no labels."
    )

    # Strip data-URI prefix hvis noedvendigt
    raw_b64 = body.existing_image_b64
    if raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[-1]

    img_bytes = _base64.b64decode(raw_b64)
    mime = "image/jpeg" if img_bytes[:3] == b'\xff\xd8\xff' else "image/png"
    data_uri = f"data:{mime};base64,{raw_b64}"

    # prompt_strength 0.70 = prompten faar 70% indflydelse, billedet 30%
    # Lavere vaerdier (0.45) gav ingen synlig aendring fordi billedet dominerede totalt
    flux_input: dict = {
        "prompt": tweak_prompt,
        "image": data_uri,
        "prompt_strength": 0.70,
        "aspect_ratio": "1:1",
        "output_format": "jpg",
        "output_quality": 92,
        "num_outputs": 1,
        "num_inference_steps": 28,
        "go_fast": True,
    }

    payload = {"version": FLUX_VERSION, "input": flux_input}
    headers = {**_replicate_headers(), "Prefer": "wait=55"}

    try:
        async with httpx.AsyncClient(timeout=65) as client:
            res = await client.post(f"{REPLICATE_BASE}/predictions", json=payload, headers=headers)

        if not res.is_success:
            raise Exception(f"FLUX HTTP {res.status_code}: {res.text[:300]}")

        data = res.json()

        # Poll hvis ikke faerdig endnu
        if data.get("status") != "succeeded":
            pred_id = data.get("id")
            if not pred_id:
                raise Exception("Intet prediction-id fra FLUX")
            poll_headers = {
                "Authorization": f"Bearer {REPLICATE_API_KEY}",
                "Content-Type": "application/json",
            }
            async with httpx.AsyncClient(timeout=60) as client:
                for _ in range(30):
                    poll = await client.get(
                        f"{REPLICATE_BASE}/predictions/{pred_id}",
                        headers=poll_headers
                    )
                    pdata = poll.json()
                    status = pdata.get("status")
                    if status == "succeeded":
                        data = pdata
                        break
                    elif status in ("failed", "canceled"):
                        err = pdata.get("error", "ukendt fejl")
                        raise Exception(f"FLUX fejlede: {err}")
                    await asyncio.sleep(2)
                else:
                    raise Exception("Timeout: FLUX svarede ikke inden for 60 sekunder")

        # Hent output-billedet
        output = data.get("output") or []
        image_url = output[0] if isinstance(output, list) and output else (
            output if isinstance(output, str) else None
        )
        if not image_url:
            raise Exception(f"Ingen URL i FLUX output: {output!r}")

        async with httpx.AsyncClient(timeout=30) as client:
            img_res = await client.get(image_url)
        if not img_res.is_success:
            raise Exception(f"Kunne ikke hente billede: HTTP {img_res.status_code}")

        rendered_b64 = _base64.b64encode(img_res.content).decode()
        out_bytes = img_res.content
        out_mime = "image/jpeg" if out_bytes[:3] == b'\xff\xd8\xff' else "image/png"

        logger.info(
            "tweak-reference OK, aendring: '%s', billede: %d bytes",
            body.tweak_prompt[:80], len(out_bytes)
        )

        return {
            "rendered_image_b64": rendered_b64,
            "revised_prompt": tweak_prompt,
            "mime": out_mime,
            "model": "flux-dev-tweak",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Fejl i tweak-reference: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/image-to-3d")
async def image_to_3d(body: ImageTo3DRequest):
    """
    Sender referencebilledet direkte til TRELLIS og returnerer et task_id til polling.
    Render-prompten sikrer allerede at billedet er kabelFrit og printegnet —
    den tidligere nano-banana cleanup-runde er derfor fjernet.
    """
    prediction_id = await _start_trellis(body.image_base64)

    task_id = uuid.uuid4().hex
    _tasks[task_id] = {
        "replicate_id": prediction_id,
        "original_image_b64": body.image_base64,
        "initial_prompt": body.prompt,
    }
    return {"task_id": task_id}


@router.get("/status/{task_id}")
async def get_status(task_id: str):
    """
    Poller status på en Replicate TripoSR prediction.
    Returnerer: status, progress (0-100), model_url, thumbnail_url.
    """
    task = _tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' ikke fundet")

    async with httpx.AsyncClient(timeout=15) as client:
        res = await client.get(
            f"{REPLICATE_BASE}/predictions/{task['replicate_id']}",
            headers=_replicate_headers(),
        )

    if not res.is_success:
        raise HTTPException(status_code=res.status_code, detail=res.text)

    data = res.json()
    status, progress = _map_status(data["status"], data.get("output"))

    # TRELLIS returnerer output som dict med model_file (GLB) og color_video
    output = data.get("output")
    model_url = None
    if isinstance(output, dict):
        model_url = output.get("model_file")
    elif isinstance(output, list):
        for url in (output or []):
            if isinstance(url, str) and any(url.endswith(ext) for ext in (".obj", ".glb", ".stl", ".ply")):
                model_url = url
                break
        if model_url is None and output:
            model_url = output[0]

    return {
        "status": status,
        "progress": progress,
        "model_url": model_url,
        "thumbnail_url": None,
    }


@router.post("/refine")
async def refine_model(body: RefineRequest):
    """
    Forfiner modellen i to trin:
      1. DALL-E 3 genererer et nyt, forfinet referencebillede ud fra prompt + kontekst
      2. Det nye billede sendes til TripoSR for en ny 3D model

    Returnerer nyt task_id – klienten poller igen via /status/{task_id}.
    """
    task = _tasks.get(body.task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{body.task_id}' ikke fundet")

    initial_prompt = task.get("initial_prompt", "")

    # ── Trin 1: FLUX-schnell genererer nyt referencebillede ──────────────────
    flux_prompt = (
        "Professional product studio photography of a single 3D-printable physical object, "
        "pure white background, soft even studio lighting, sharp edges and details, "
        "3/4 front angle view, no shadows, no text, no people. "
        f"The object is: {initial_prompt or 'a 3D object'}. "
        f"Modification: {body.prompt}. "
        "Photorealistic render, high detail, suitable as 3D modeling reference."
    )

    flux_payload = {
        "version": FLUX_VERSION,
        "input": {
            "prompt": flux_prompt,
            "aspect_ratio": "1:1",
            "output_format": "png",
            "output_quality": 95,
            "num_outputs": 1,
            "num_inference_steps": 4,
            "go_fast": True,
        },
    }

    flux_headers = {**_replicate_headers(), "Prefer": "wait=55"}
    async with httpx.AsyncClient(timeout=60) as client:
        flux_res = await client.post(f"{REPLICATE_BASE}/predictions", json=flux_payload, headers=flux_headers)

    if not flux_res.is_success:
        raise HTTPException(status_code=flux_res.status_code, detail=f"FLUX fejl: {flux_res.text}")

    flux_data = flux_res.json()
    flux_output = flux_data.get("output") or []
    flux_image_url = flux_output[0] if flux_output else None
    if not flux_image_url:
        raise HTTPException(status_code=500, detail="FLUX returnerede intet billede")

    async with httpx.AsyncClient(timeout=30) as client:
        img_res = await client.get(flux_image_url)
    import base64
    refined_b64 = base64.b64encode(img_res.content).decode()

    # ── Trin 2: TRELLIS genererer ny 3D model fra FLUX billedet ──────────
    prediction_id = await _start_trellis(refined_b64)

    new_task_id = uuid.uuid4().hex
    _tasks[new_task_id] = {
        "replicate_id": prediction_id,
        "original_image_b64": refined_b64,
        "initial_prompt": f"{initial_prompt} + {body.prompt}".strip(" +"),
    }
    return {"task_id": new_task_id}


@router.post("/enhance-prompt")
async def enhance_prompt(body: EnhancePromptRequest):
    """
    Bruger OpenAI GPT til at forbedre brugerens forfining-prompt.
    """
    if not openai_client:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY ikke sat i .env")

    system = (
        "Du er ekspert i 3D modellering og hjælper DDU-elever med at beskrive "
        "justeringer til 3D-printede objekter. Omskriv brugerens prompt til en "
        "præcis, teknisk og detaljeret instrukstions-prompt på engelsk til en 3D-AI. "
        "Svar kun med den forbedrede prompt – ingen forklaring eller ekstra tekst."
    )

    user_msg = (
        f"Originalt objekt: {body.sketch_context or 'ukendt'}\n"
        f"Brugerens ønske: {body.user_prompt}"
    )

    try:
        completion = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_msg},
            ],
            max_tokens=200,
            temperature=0.7,
        )
        enhanced = completion.choices[0].message.content or body.user_prompt
    except (RateLimitError, Exception):
        # Quota opbrugt eller anden fejl — returner original prompt
        enhanced = body.user_prompt

    return {"enhanced_prompt": enhanced.strip()}


@router.post("/enhance-design-prompt")
async def enhance_design_prompt(body: EnhanceDesignRequest):
    """
    Hjælper eleven med at skrive en bedre designbeskrivelse i trin 2.
    Fokus: konkrete mål, komponenter, materialer og funktion.
    """
    if not openai_client:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY ikke sat i .env")

    system = (
        "Du er en hjælpsom designcoach for gymnasieelever der laver 3D-printede prototyper. "
        "Eleven har skrevet en kort beskrivelse af hvad de vil lave. "
        "Din opgave er at omskrive beskrivelsen så den bliver mere præcis og brugbar for en AI billedgenerator. "
        "Tilføj konkrete detaljer eleven måske har glemt:\n"
        "- Dimensioner (højde, bredde, dybde i mm eller cm)\n"
        "- Materialeudtryk (glat, mat, tekstureret)\n"
        "- Formsprog (afrundede kanter, skarpe linjer, organisk, geometrisk)\n"
        "- Funktion (hvad skal objektet bruges til, hvem er brugeren)\n"
        "- Elektronik-komponenter hvis relevant (M5StickC Plus 48x26mm, sensorer, kabler)\n"
        "- Monteringsdetaljer (skruekehuller, snap-fit, hulrum til komponenter)\n\n"
        "Skriv på dansk. Bevar elevens intention men gør den skarpere. "
        "Svar KUN med den forbedrede beskrivelse — ingen forklaring, ingen indledning."
    )

    sketch_note = " Eleven har også uploadet en skitse." if body.has_sketch else ""
    user_msg = f"Elevens beskrivelse: {body.user_prompt}{sketch_note}"

    try:
        completion = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_msg},
            ],
            max_tokens=300,
            temperature=0.7,
        )
        enhanced = completion.choices[0].message.content or body.user_prompt
    except (RateLimitError, Exception):
        enhanced = body.user_prompt

    return {"enhanced_prompt": enhanced.strip()}
