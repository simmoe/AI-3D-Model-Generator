"""
Router: /api/design
Parametrisk CAD-generering med build123d (Python) + AI.

Pipeline:
  1. Bruger beskriver dele → AI foreslaar dekomponering
  2. Per del: AI genererer build123d Python-kode → backend koerer og eksporterer STL
  3. Samlet validering af alle dele
"""
import json
import os
import uuid
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger("ddu3d")

router = APIRouter()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
REPLICATE_API_KEY = os.getenv("REPLICATE_API_KEY", "")
TEMP_DIR = Path(os.getenv("TEMP_DIR", "/tmp/ddu3d"))
SERVER_BASE = os.getenv("SERVER_BASE", "http://localhost:8000")

REPLICATE_BASE = "https://api.replicate.com/v1"
FLUX_VERSION = os.getenv(
    "FLUX_VERSION",
    "6e4a938f85952bdabcc15aa329178c4d681c52bf25a0342403287dc26944661d"
)

# Python-executable til build123d (venv)
PYTHON_BIN = str(Path(__file__).parent.parent / "venv" / "bin" / "python")

# Indlaes komponentbibliotek
_COMPONENTS_PATH = Path(__file__).parent.parent / "components" / "library.json"
_B123D_TECHNIQUES_PATH = Path(__file__).parent.parent / "components" / "b123d_techniques.py"
_COMPONENTS: dict = {}
_B123D_TECHNIQUES: str = ""

def _load_components() -> dict:
    global _COMPONENTS
    if not _COMPONENTS:
        with open(_COMPONENTS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        _COMPONENTS = {c["id"]: c for c in data["components"]}
    return _COMPONENTS


def _load_b123d_techniques() -> str:
    """Indlaeser verificeret build123d teknik-reference til prompt-injektion."""
    global _B123D_TECHNIQUES
    if not _B123D_TECHNIQUES:
        if _B123D_TECHNIQUES_PATH.exists():
            _B123D_TECHNIQUES = _B123D_TECHNIQUES_PATH.read_text(encoding="utf-8")
        else:
            _B123D_TECHNIQUES = "# Ingen teknik-reference fundet"
    return _B123D_TECHNIQUES

# ── Modeller ──────────────────────────────────────────────────────────────────

class DecomposeRequest(BaseModel):
    product_description: str
    concept_image_b64: Optional[str] = None
    selected_components: list[str] = []  # komponent-id'er fra biblioteket


class PartSpec(BaseModel):
    name: str
    description: str
    role: str  # "standalone", "enclosure_base", "enclosure_lid", "bracket", etc.
    components: list[str] = []  # komponent-id'er der skal integreres i denne del
    suggested_dimensions: Optional[dict] = None
    interfaces: list[dict] = []  # [{connects_to, type, parameters, description}]


class GeneratePartRequest(BaseModel):
    part_spec: PartSpec
    product_context: str  # overordnet produkt-beskrivelse
    wall_thickness: float = 2.0
    tolerance: float = 0.3
    selected_components: list[str] = []
    concept_image_b64: Optional[str] = None  # Konceptbillede til visuel reference
    shared_parameters: dict = {}  # Delte maal fra decompose (sikrer dele passer sammen)


class CompileScadRequest(BaseModel):
    scad_code: str
    filename: Optional[str] = None


class RefinePartRequest(BaseModel):
    scad_code: str
    feedback: str
    part_spec: PartSpec


class RenderPartConceptRequest(BaseModel):
    part_name: str
    part_description: str
    part_role: str
    product_description: str
    concept_image_b64: Optional[str] = None  # Fuldt produkt-konceptbillede


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/components")
async def list_components():
    """Returnerer hele komponentbiblioteket."""
    components = _load_components()
    return {"components": list(components.values())}


@router.get("/components/{component_id}")
async def get_component(component_id: str):
    """Returnerer data for en specifik komponent."""
    components = _load_components()
    if component_id not in components:
        raise HTTPException(status_code=404, detail=f"Komponent '{component_id}' ikke fundet")
    return components[component_id]


@router.post("/decompose")
async def decompose_product(body: DecomposeRequest):
    """
    AI analyserer produktbeskrivelsen og foreslaar en opdeling i printbare dele.
    Returnerer en liste af PartSpec-objekter.
    """
    from openai import OpenAI, RateLimitError
    import httpx

    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY ikke konfigureret")

    client = OpenAI(api_key=OPENAI_API_KEY, timeout=httpx.Timeout(60.0, connect=10.0))
    components = _load_components()

    # Byg komponent-kontekst
    comp_info = ""
    for cid in body.selected_components:
        if cid in components:
            c = components[cid]
            dims = c["dimensions"]
            comp_info += (
                f"\n- {c['name']} ({cid}): {dims['width']}x{dims['depth']}x{dims['height']}mm. "
                f"{c['description']}"
            )
            if "mounting" in c:
                comp_info += f" Montering: {c['mounting'].get('type', 'ukendt')}."

    system_prompt = """Du er en erfaren produktdesigner og ingenioer specialiseret i FDM 3D-print.

Din opgave: Analyser produktbeskrivelsen OG konceptbilledet, og afgoer hvordan produktet bedst realiseres som 3D-print.

SPROG: ALLE tekster SKAL vaere paa dansk.

=== REGEL 1: FORETRAEK FAERREST MULIGE DELE ===

De FLESTE produkter printes bedst som ET STYKKE. Taenk dig om FoER du tilfoeger en del.

Integrerede geometriske features er IKKE separate dele:
- Haandtag paa en kop → del af koppen (sweep langs kurve)
- Fod paa en vase → del af vasen (chamfer/fillet paa bunden)
- Knop paa et laag → del af laaget (cylinder/sphere paa toppen)
- Ribber, kanter, falser → geometri, ikke en del

Opdel KUN naar der er en KONKRET FYSISK GRUND:
1. Delen SKAL vaere AFTAGELIG (laag der tages af, batteri-cover)
2. Produktet er STOERRE end printbed (~220x220x250mm)
3. Elektronik der SKAL monteres fra FORSKELLIGE SIDER
4. Brugeren har EKSPLICIT bedt om opdeling

Eksempler paa KORREKT dekomponering:
- "En kop" → 1 del (krop + haandtag i eet stykke)
- "En kop med laag" → 2 dele — FORDI laaget er aftageligt
- "En vase" → 1 del
- "Arduino-boks med display" → 2 dele (base, laag med display-hul)
- "En skaal" → 1 del
- "Telefonholder" → 1 del

=== REGEL 2: NAAR DU OPDELER — INTERFACES ER OBLIGATORISKE ===

Hver del der FYSISK ROERER en anden del SKAL have et "interfaces"-array.
Interfacet definerer PRAECIS hvordan dele passer sammen med delte maal.

Interface-typer: lip_fit | snap_fit | screw_post | press_fit | sliding_fit

"shared_parameters" er et GLOBALT objekt med ALLE numeriske maal der deles mellem dele.
BEGGE dele i en samling SKAL referere til de SAMME vaerdier.

Eksempel for kop med aftageligt laag:
- shared_parameters: {"body_outer_diameter": 80, "wall": 2, "lip_height": 4, "tolerance": 0.3}
- Krop-interface: "Top-kant med ydre diameter = body_outer_diameter, indvendig lip hoejde = lip_height"
- Laag-interface: "Indvendig diameter = body_outer_diameter + tolerance, nedhaengende kant = lip_height"

=== MATCH BILLEDET ===

Kig grundigt paa konceptbilledet (hvis vedlagt). Beskriv PRAECIST den geometriske form:
- Er den rund, cylindrisk, konisk, organisk, kantet?
- Specifikke maal: "cylindrisk krop med diameter ~70mm"
- Kurver, vinkler, overgange mellem former
- Design-elementer: haandtag, knop, rillemoenster, osv.

=== CAD-TEKNIKKER (build123d/Python) ===

Beskriv gerne hvilke teknikker der passer:
- Hul cylinder (Cylinder + offset/shell) til runde kroppe
- Fillets og chamfers paa kanter
- Loft mellem profiler (kegleform, organiske former)
- Sweep langs kurve (haandtag, kanaler)
- Boolean operationer (union, subtract, intersect)

=== PRINT-REGLER ===

- Print-orientering: store flade flader nedad
- Vaegtykkelse minimum 1.5mm, anbefalet 2mm
- Tolerancer for samling: typisk 0.3mm
- Overhaeng max 45 grader uden support

Returner JSON med denne struktur:
{
  "parts": [
    {
      "name": "kort_navn",
      "description": "DETALJERET geometrisk beskrivelse med form, kurver, maal, saerlige features.",
      "role": "standalone|enclosure_base|enclosure_lid|bracket|mount|handle|custom",
      "components": ["komponent_id"],
      "suggested_dimensions": {"width": 80, "depth": 80, "height": 100},
      "interfaces": [
        {
          "connects_to": "anden_del_navn",
          "type": "lip_fit",
          "parameters": {"outer_diameter": 80, "lip_height": 4},
          "description": "Praecis beskrivelse af samlingen og dimensionskrav"
        }
      ]
    }
  ],
  "shared_parameters": {
    "body_outer_diameter": 80,
    "wall_thickness": 2
  },
  "assembly_notes": "Hvordan delene samles (eller 'Printes som eet stykke')",
  "print_notes": "Anbefalinger til print-indstillinger",
  "design_summary": "Kort opsummering af visuelt design fra billedet"
}

VIGTIG: Hvis produktet er 1 del → interfaces: [], shared_parameters: {}

Returner KUN valid JSON, ingen markdown-formattering."""

    # Byg besked — med eller uden billede (vision)
    user_content = []

    if body.concept_image_b64:
        # Billedet er med — brug vision
        img_data = body.concept_image_b64
        if img_data.startswith("data:"):
            # Allerede data-URL format
            img_url = img_data
        else:
            img_url = f"data:image/png;base64,{img_data}"

        user_content.append({
            "type": "image_url",
            "image_url": {"url": img_url, "detail": "high"}
        })

    text_msg = f"Produkt: {body.product_description}"
    if comp_info:
        text_msg += f"\n\nKomponenter der skal integreres:{comp_info}"
    if not body.concept_image_b64:
        text_msg += "\n\n(Intet konceptbillede tilgaengeligt — brug kun teksten.)"

    user_content.append({"type": "text", "text": text_msg})

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            temperature=0.3,
            max_tokens=2000,
            response_format={"type": "json_object"}
        )

        result_text = response.choices[0].message.content
        result = json.loads(result_text)
        return result

    except RateLimitError as e:
        logger.warning("OpenAI rate limit ved decompose: %s", e)
        raise HTTPException(status_code=429, detail="OpenAI rate limit. Proev igen om lidt.")
    except httpx.TimeoutException:
        logger.error("OpenAI timeout ved decompose (60s)")
        raise HTTPException(status_code=504, detail="AI-svar tog for lang tid (over 60 sekunder). Proev igen.")
    except json.JSONDecodeError:
        logger.error("Kunne ikke parse AI-svar som JSON: %s", result_text)
        raise HTTPException(status_code=500, detail="AI returnerede ugyldigt JSON")
    except Exception as e:
        logger.error("Fejl i decompose: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/render-part-concept")
async def render_part_concept(body: RenderPartConceptRequest):
    """
    Genererer et fokuseret konceptbillede af en enkelt del via nano-banana-pro.
    Bruger Gemini 3 Pro reasoning til at forstaa referencebilledet og isolere
    den specifikke del — langt bedre end FLUX der bare reproducerer hele objektet.
    Falder tilbage til FLUX-dev hvis nano-banana-pro fejler (high demand).
    """
    import base64 as _base64
    import asyncio

    if not REPLICATE_API_KEY:
        raise HTTPException(status_code=503, detail="REPLICATE_API_KEY ikke konfigureret")

    headers = {
        "Authorization": f"Bearer {REPLICATE_API_KEY}",
        "Content-Type": "application/json",
        "Prefer": "wait=60",
    }
    poll_headers = {
        "Authorization": f"Bearer {REPLICATE_API_KEY}",
        "Content-Type": "application/json",
    }

    # Oversaet danske del-beskrivelser til engelsk
    from routers.generate import _translate_to_english
    logger.info("[nano-pro] '%s' — oversaetter til engelsk...", body.part_name)
    part_name_en = _translate_to_english(body.part_name)
    part_desc_en = _translate_to_english(body.part_description)
    part_role_en = _translate_to_english(body.part_role)
    product_desc_en = _translate_to_english(body.product_description)

    # Fokuseret prompt der isolerer denne ene del.
    # nano-banana-pro (Gemini 3 Pro) forstaar visuelt indhold — den kan
    # se referencebilledet og udtraekke den specifikke del.
    part_prompt = (
        f"Look at the reference image of the full product. "
        f"Now create a SEPARATE, ISOLATED rendering of ONLY this one part: {part_name_en}. "
        f"Part description: {part_desc_en}. "
        f"This part's role: {part_role_en}. "
        f"The full product is: {product_desc_en}. "
        "CRITICAL INSTRUCTION: Show ONLY this single part, extracted and isolated from the product. "
        "Do NOT show the full assembled product. Remove all other parts. "
        "The part is a single FDM 3D-printed plastic component in matte light grey PLA. "
        "Functional 3D-print geometry with appropriate features: "
        "chamfered edges, ribs, mounting features — as appropriate for this specific part. "
        "Pure white background, bright even diffuse studio lighting, zero shadows. "
        "Slight 3/4 front-top isometric view, centered in frame, floating slightly above ground. "
        "ONE part only. No text, no labels, no electronics visible. "
        "Photorealistic render, high detail, dimensionally plausible proportions."
    )

    # Byg image_input array med referencebilledet (hvis tilgaengeligt)
    image_input = []
    if body.concept_image_b64:
        img_data = body.concept_image_b64
        if img_data.startswith("data:"):
            image_input.append(img_data)
        else:
            # Detect MIME fra raa bytes
            try:
                raw = _base64.b64decode(img_data[:32])
                mime_type = "image/jpeg" if raw[:3] == b'\xff\xd8\xff' else "image/png"
            except Exception:
                mime_type = "image/png"
            image_input.append(f"data:{mime_type};base64,{img_data}")

    # ── Primaer: nano-banana-pro (Gemini 3 Pro reasoning) ──────────────────
    nano_error = ""
    try:
        nano_input: dict = {
            "prompt": part_prompt,
            "aspect_ratio": "1:1",
            "output_format": "jpg",
            "resolution": "1K",
            "safety_filter_level": "block_only_high",
        }
        if image_input:
            nano_input["image_input"] = image_input
            logger.info("[nano-pro] '%s' — sender med referencebillede (%d tegn data-URI)", body.part_name, len(image_input[0]))
        else:
            logger.info("[nano-pro] '%s' — sender UDEN referencebillede", body.part_name)

        # Model-baseret endpoint: /v1/models/{owner}/{name}/predictions
        # IKKE /v1/predictions med "model" felt — det giver 422
        payload = {"input": nano_input}
        endpoint = f"{REPLICATE_BASE}/models/google/nano-banana-pro/predictions"

        # Retry op til 3 gange ved 429/503 (high demand)
        for attempt in range(3):
            logger.info("[nano-pro] '%s' — forsoeg %d/3, POST %s", body.part_name, attempt + 1, endpoint)
            async with httpx.AsyncClient(timeout=120) as client:
                res = await client.post(
                    endpoint,
                    json=payload,
                    headers=headers,
                )
            if res.status_code == 429:
                retry_after = 15
                try:
                    retry_after = int(res.json().get("retry_after", 15))
                except Exception:
                    pass
                logger.warning(
                    "nano-banana-pro 429 for '%s', venter %ds (forsoeg %d/3)",
                    body.part_name, retry_after, attempt + 1,
                )
                await asyncio.sleep(retry_after + 1)
                continue
            break

        if not res.is_success:
            err_text = res.text[:300]
            logger.error("[nano-pro] '%s' — HTTP %d: %s", body.part_name, res.status_code, err_text)
            raise Exception(f"nano-banana-pro HTTP {res.status_code}: {err_text}")

        data = res.json()
        logger.info("[nano-pro] '%s' — svar: status=%s, id=%s", body.part_name, data.get("status"), data.get("id"))

        # Poll hvis ikke faerdig endnu
        if data.get("status") not in ("succeeded",):
            pred_id = data.get("id")
            if not pred_id:
                raise Exception("Intet prediction-id fra nano-banana-pro")
            logger.info("[nano-pro] '%s' — poller prediction %s...", body.part_name, pred_id)
            async with httpx.AsyncClient(timeout=60) as client:
                for _ in range(60):  # op til 120 sekunder
                    poll = await client.get(
                        f"{REPLICATE_BASE}/predictions/{pred_id}",
                        headers=poll_headers,
                    )
                    pdata = poll.json()
                    status = pdata.get("status")
                    if _ % 5 == 0 or status in ("succeeded", "failed", "canceled"):
                        logger.info("[nano-pro] '%s' — poll %d: status=%s", body.part_name, _ + 1, status)
                    if status == "succeeded":
                        data = pdata
                        break
                    elif status in ("failed", "canceled"):
                        err = pdata.get("error", "ukendt fejl")
                        logger.error("[nano-pro] '%s' — FEJLEDE: %s", body.part_name, err[:300])
                        raise Exception(f"nano-banana-pro fejlede: {err}")
                    await asyncio.sleep(2)
                else:
                    logger.error("[nano-pro] '%s' — TIMEOUT efter 120s polling", body.part_name)
                    raise Exception("Timeout: nano-banana-pro svarede ikke inden for 120 sekunder")

        # Hent output — nano-banana-pro returnerer enten string eller list
        nb_raw = data.get("output")
        nb_url = nb_raw if isinstance(nb_raw, str) else (nb_raw[0] if nb_raw else None)
        if not nb_url or not str(nb_url).startswith("http"):
            logger.error("[nano-pro] '%s' — ugyldigt output: %r", body.part_name, nb_raw)
            raise Exception(f"Ingen gyldig URL i nano-banana-pro output: {nb_raw!r}")

        logger.info("[nano-pro] '%s' — downloader billede fra %s...", body.part_name, nb_url[:80])
        async with httpx.AsyncClient(timeout=30) as client:
            img_res = await client.get(nb_url)
        if not img_res.is_success:
            raise Exception(f"Kunne ikke hente billede: HTTP {img_res.status_code}")

        raw_bytes = img_res.content
        rendered_b64 = _base64.b64encode(raw_bytes).decode()
        mime = "image/jpeg" if raw_bytes[:3] == b'\xff\xd8\xff' else "image/png"

        logger.info(
            "[nano-pro] '%s' — OK! %d bytes, %s",
            body.part_name, len(raw_bytes), mime,
        )
        return {
            "part_name": body.part_name,
            "part_image_b64": rendered_b64,
            "mime": mime,
            "prompt_used": part_prompt,
            "model": "nano-banana-pro",
        }

    except Exception as e:
        nano_error = str(e)
        logger.warning(
            "[nano-pro] '%s' — FALLBACK: %s",
            body.part_name, nano_error[:300],
        )

    # ── Fallback: FLUX-dev (uden referencebillede — FLUX kan ikke isolere dele) ──
    logger.info("[FLUX-fallback] '%s' — starter FLUX-dev fallback...", body.part_name)
    flux_input: dict = {
        "prompt": part_prompt,
        "aspect_ratio": "1:1",
        "output_format": "jpg",
        "output_quality": 90,
        "num_outputs": 1,
        "num_inference_steps": 28,
        "go_fast": True,
    }
    payload = {"version": FLUX_VERSION, "input": flux_input}

    try:
        for attempt in range(3):
            async with httpx.AsyncClient(timeout=65) as client:
                res = await client.post(
                    f"{REPLICATE_BASE}/predictions",
                    json=payload,
                    headers=headers,
                )
            if res.status_code == 429:
                retry_after = 12
                try:
                    retry_after = int(res.json().get("retry_after", 12))
                except Exception:
                    pass
                logger.warning(
                    "FLUX fallback 429 for '%s', venter %ds (forsoeg %d/3)",
                    body.part_name, retry_after, attempt + 1,
                )
                await asyncio.sleep(retry_after + 1)
                continue
            break

        if not res.is_success:
            raise Exception(f"FLUX HTTP {res.status_code}: {res.text[:300]}")

        data = res.json()

        if data.get("status") != "succeeded":
            pred_id = data.get("id")
            if not pred_id:
                raise Exception("Intet prediction-id returneret fra FLUX")
            async with httpx.AsyncClient(timeout=60) as client:
                for _ in range(30):
                    poll = await client.get(
                        f"{REPLICATE_BASE}/predictions/{pred_id}",
                        headers=poll_headers,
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

        output = data.get("output") or []
        image_url = output[0] if isinstance(output, list) and output else (
            output if isinstance(output, str) else None
        )
        if not image_url:
            raise Exception(f"Ingen gyldig URL i FLUX output: {output!r}")

        async with httpx.AsyncClient(timeout=30) as client:
            img_res = await client.get(image_url)
        if not img_res.is_success:
            raise Exception(f"Kunne ikke hente billede: HTTP {img_res.status_code}")

        raw_bytes = img_res.content
        rendered_b64 = _base64.b64encode(raw_bytes).decode()
        mime = "image/jpeg" if raw_bytes[:3] == b'\xff\xd8\xff' else "image/png"

        logger.info(
            "render-part-concept OK (FLUX fallback) for '%s', %d bytes",
            body.part_name, len(raw_bytes),
        )
        return {
            "part_name": body.part_name,
            "part_image_b64": rendered_b64,
            "mime": mime,
            "prompt_used": part_prompt,
            "model": "flux-dev-fallback",
            "nano_error": nano_error,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Fejl i render-part-concept for '%s': %s", body.part_name, e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-part")
async def generate_part(body: GeneratePartRequest):
    """
    AI genererer build123d Python-kode for en enkelt del baseret paa PartSpec.
    Returnerer scad_code (Python) + kompileret STL-url.
    """
    from openai import OpenAI, RateLimitError
    import httpx

    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY ikke konfigureret")

    client = OpenAI(api_key=OPENAI_API_KEY, timeout=httpx.Timeout(60.0, connect=10.0))
    components = _load_components()

    # Byg detaljeret komponent-info for dele der skal integreres
    comp_details = ""
    for cid in body.part_spec.components:
        if cid in components:
            c = components[cid]
            dims = c["dimensions"]
            comp_details += f"\n\n=== {c['name']} ({cid}) ===\n"
            comp_details += f"Ydre maal: {dims['width']} x {dims['depth']} x {dims['height']} mm\n"

            if "mounting" in c:
                m = c["mounting"]
                comp_details += f"Montering: {m['type']}"
                if "tolerance" in m:
                    comp_details += f", tolerance: {m['tolerance']}mm"
                if "holes" in m:
                    comp_details += f", skruehuller: {json.dumps(m['holes'])}"
                    comp_details += f", hul-diameter: {m.get('hole_diameter', '?')}mm"
                comp_details += "\n"

            if "ports" in c:
                for port in c["ports"]:
                    comp_details += (
                        f"Port '{port['name']}': side={port['side']}, "
                        f"offset_x={port.get('offset_x', 0)}, "
                        f"offset_y={port.get('offset_y', 0)}, "
                        f"aabning={port['width']}x{port['height']}mm\n"
                    )

            if "display" in c:
                d = c["display"]
                comp_details += (
                    f"Display: side={d['side']}, "
                    f"offset={d.get('offset_x', 0)}x{d.get('offset_y', 0)}, "
                    f"synligt omraade={d['width']}x{d['height']}mm\n"
                )

            if "clearance" in c:
                cl = c["clearance"]
                comp_details += f"Frigang: {json.dumps({k: v for k, v in cl.items() if k != 'notes'})}"
                if "notes" in cl:
                    comp_details += f" ({cl['notes']})"
                comp_details += "\n"

    dims_hint = ""
    if body.part_spec.suggested_dimensions:
        d = body.part_spec.suggested_dimensions
        dims_hint = f"\nForeslaaede maal: {d.get('width', '?')} x {d.get('depth', '?')} x {d.get('height', '?')} mm"

    # Byg interface-krav fra shared_parameters + interfaces
    interface_section = ""
    if body.shared_parameters:
        param_lines = "\n".join(f"    {k} = {v}" for k, v in body.shared_parameters.items())
        interface_section += f"""
DELTE MAL (definer som Python-variabler med PRAECIS disse vaerdier):
{param_lines}
"""
    if body.part_spec.interfaces:
        for iface in body.part_spec.interfaces:
            interface_section += f"\nINTERFACE med '{iface.get('connects_to', '?')}':"
            interface_section += f"\n    Samlingstype: {iface.get('type', '?')}"
            if iface.get('description'):
                interface_section += f"\n    Krav: {iface['description']}"
            if iface.get('parameters'):
                for pname, pval in iface['parameters'].items():
                    interface_section += f"\n    {pname} = {pval}"

    # Indlaes teknik-reference
    technique_ref = _load_b123d_techniques()

    system_prompt = f"""Du er en ekspert i build123d (Python CAD-bibliotek) og parametrisk 3D-modellering til FDM 3D-print.

Generér build123d Python-kode for den beskrevne del. Foelg disse regler STRIKT:

VIGTIGST — FORM MATCHER KONCEPTBILLEDE OG BESKRIVELSE:
- Hvis et konceptbillede er vedlagt: kig paa det og match formen saa taet som muligt.
- Delens form SKAL matche produktbeskrivelsen. Lav IKKE en generisk rektangulaer boks.
- Runde former -> Cylinder. Konisk -> Cone. Organisk -> loft() mellem profiler.
- Taenk paa produktets IDENTITET, ikke bare dens dimensioner.

INTERFACE-KRAV (HVIS ANGIVET):
- Delte maal SKAL defineres som Python-variabler med PRAECIS de angivne vaerdier
- Interface-dimensioner SKAL overholdes noejagtigt — de sikrer at dette del passer med andre dele
- Brug ALTID tolerance-variablen naar du laver samlingsflader
- Alle dele i produktet bruger de SAMME delte maal — aendr dem IKKE

ROLLE-SPECIFIKT DESIGN:
- standalone: Dette er HELE produktet i eet stykke. Integrer alle features (haandtag, fod, osv.) direkte.
- enclosure_base: Vaegge, bund, lip/kant til laag, monteringsposter til komponenter
- enclosure_lid: Kantsamling der matcher basen PRAECIST via delte maal, display-vinduer, ventilation
- bracket: L-form eller U-form med skruehuller, forstærkningsribber
- mount: Praecist match til komponentens montering
- handle: Ergonomisk greb, afrundede kanter via fillet()
- custom: Foelg beskrivelsen noeje

DESIGN-REGLER:
- Vaegtykkelse: {body.wall_thickness}mm
- Tolerance for samling: {body.tolerance}mm
- Alle maal i millimeter
- Print-orientering: Stoerste flade side nedad (minimér support)
- Brug fillet() og chamfer() til afrundede kanter — det er build123d's styrke!
- Ingen overhaeng over 45 grader uden support-design

BUILD123D KODE-REGLER:
- Importer ALTID: import build123d as bd
- Brug BuildPart() context manager til at bygge geometri
- Definer vigtige maal som variabler oeverst
- Tilfoej kommentarer paa dansk der forklarer hver sektion
- Koden SKAL gemme resultatet til STL via: bd.export_stl(part.part, OUTPUT_PATH)
- OUTPUT_PATH er en variabel der gives som argument — brug sys.argv[1]
- Scriptet SKAL kunne koeres som: python script.py /path/to/output.stl

KODE-SKABELON (foelg denne struktur):
```python
import build123d as bd
import sys

OUTPUT_PATH = sys.argv[1]

# --- Parametre ---
wall = {body.wall_thickness}
tolerance = {body.tolerance}
# (tilfoej del-specifikke parametre her)

# --- Byg del ---
with bd.BuildPart() as part:
    # ... geometri her ...
    pass

# --- Eksporter ---
bd.export_stl(part.part, OUTPUT_PATH)
```

VIGTIGE BUILD123D-PATTERNS:
- Hul cylinder (kop): Cylinder() + offset(amount=-wall, openings=faces().sort_by(Axis.Z)[-1:])
- Fillet paa kanter: fillet(edges, radius) eller part.edges().filter_by(...).fillet(r)
- Chamfer: chamfer(edges, length)
- Boolean subtract: mode=bd.Mode.SUBTRACT i en operation
- Boolean add: mode=bd.Mode.ADD (default)
- Placer objekter: with bd.Locations([(x, y, z), ...]): eller translate()
- Radiale placeringer: with bd.PolarLocations(radius, count):
- Loft: bd.loft() mellem sketches paa forskellige planer
- Sweep: bd.sweep() langs en path

FEJL AT UNDGAA:
- export_stl er en MODUL-funktion: bd.export_stl(part.part, path) — IKKE part.export_stl()
- Brug bd.Axis.Z (ikke bare Axis.Z) naar du refererer uden for BuildPart kontekst
- shell() hedder bd.offset() i build123d — brug offset(amount=-wall, openings=...)
- SlotOverall(width=LAENGDE, height=BREDDE) — der er INGEN 'length' parameter!
- SlotOverall KRAEVER width > height! width er den LANGE side, height den KORTE. Ellers ValueError.
- Cylinder centreres paa XY og gaar opad fra Z=0 (hoejde i +Z retning)
- fillet() fejler hvis radius er for stor — brug ALTID try/except og ALDRIG fillet paa ALLE kanter:
  try:
      bd.fillet(part.edges().filter_by(bd.Axis.Z), radius=min(2, wall/2))
  except ValueError:
      pass  # Spring fillet over hvis radius er for stor
- Fillet-radius SKAL vaere mindre end halvdelen af den mindste tilstoedende flade
- Filtrer ALTID kanter: part.edges().filter_by(bd.Axis.Z) eller part.edges().sort_by(bd.Axis.Z)[-4:]

REFERENCE — VERIFICEREDE TEKNIKKER:
{technique_ref}

Returner KUN Python-kode. Ingen markdown, ingen forklaring udenfor koden.
Start med # Filnavn: del_navn.py som foerste linje."""

    user_text = f"""Del: {body.part_spec.name}
Rolle: {body.part_spec.role}
Beskrivelse: {body.part_spec.description}
{dims_hint}

Produkt-kontekst: {body.product_context}"""

    if interface_section:
        user_text += f"\n\n=== SAMLINGS-KRAV ==={interface_section}"

    if comp_details:
        user_text += f"\n\nKomponenter der skal integreres i denne del:{comp_details}"

    # Byg besked — med eller uden billede (vision)
    user_content = []

    if body.concept_image_b64:
        img_data = body.concept_image_b64
        if img_data.startswith("data:"):
            img_url = img_data
        else:
            img_url = f"data:image/png;base64,{img_data}"
        user_content.append({
            "type": "image_url",
            "image_url": {"url": img_url, "detail": "low"}
        })
        user_text += "\n\nKonceptbilledet viser det oenskede design. Match formen saa taet som muligt."

    user_content.append({"type": "text", "text": user_text})

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            temperature=0.2,
            max_tokens=4000
        )

        cad_code = response.choices[0].message.content.strip()

        # Fjern evt. markdown code-fences
        if cad_code.startswith("```"):
            lines = cad_code.split("\n")
            cad_code = "\n".join(
                lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
            )

        # Kompiler til STL via build123d
        compile_result = _compile_python_cad(cad_code, body.part_spec.name)

        return {
            "scad_code": cad_code,
            "stl_url": compile_result.get("stl_url"),
            "compile_log": compile_result.get("log", ""),
            "compile_success": compile_result.get("success", False),
            "part_name": body.part_spec.name
        }

    except RateLimitError as e:
        logger.warning("OpenAI rate limit ved generate-part: %s", e)
        raise HTTPException(status_code=429, detail="OpenAI rate limit. Proev igen om lidt.")
    except httpx.TimeoutException:
        logger.error("OpenAI timeout ved generate-part (60s)")
        raise HTTPException(status_code=504, detail="AI-svar tog for lang tid (over 60 sekunder). Proev igen.")
    except Exception as e:
        logger.error("Fejl i generate-part: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/refine-part")
async def refine_part(body: RefinePartRequest):
    """
    Bruger giver feedback paa en del → AI justerer Python CAD-koden.
    """
    from openai import OpenAI, RateLimitError
    import httpx

    if not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY ikke konfigureret")

    client = OpenAI(api_key=OPENAI_API_KEY, timeout=httpx.Timeout(60.0, connect=10.0))

    system_prompt = """Du er en ekspert i build123d (Python CAD-bibliotek) og 3D-print.
Du modtager eksisterende build123d Python-kode og brugerens feedback.
Returner den OPDATEREDE Python-kode med de oenskede aendringer.
Bevar al eksisterende struktur og kommentarer.
Returner KUN Python-kode, ingen forklaring udenfor koden.

KRITISKE REGLER:
- Importer ALTID: import build123d as bd og import sys
- Brug sys.argv[1] som output-sti
- Eksporter med: bd.export_stl(part.part, OUTPUT_PATH)
- export_stl er en MODUL-funktion, IKKE en metode paa Part
- Brug BuildPart() context manager
- Brug fillet() og chamfer() til afrundede kanter
- offset(amount=-wall, openings=...) til at lave hule former (shell)
- mode=bd.Mode.SUBTRACT for boolean subtraktion"""

    user_msg = f"""Nuvaerende Python CAD-kode (build123d):
```python
{body.scad_code}
```

Del: {body.part_spec.name} ({body.part_spec.role})
Beskrivelse: {body.part_spec.description}

Brugerens feedback / oenskede aendringer:
{body.feedback}"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg}
            ],
            temperature=0.2,
            max_tokens=4000
        )

        cad_code = response.choices[0].message.content.strip()
        if cad_code.startswith("```"):
            lines = cad_code.split("\n")
            cad_code = "\n".join(
                lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
            )

        compile_result = _compile_python_cad(cad_code, body.part_spec.name)

        return {
            "scad_code": cad_code,
            "stl_url": compile_result.get("stl_url"),
            "compile_log": compile_result.get("log", ""),
            "compile_success": compile_result.get("success", False),
            "part_name": body.part_spec.name
        }

    except RateLimitError as e:
        logger.warning("OpenAI rate limit ved refine-part: %s", e)
        raise HTTPException(status_code=429, detail="OpenAI rate limit. Proev igen om lidt.")
    except httpx.TimeoutException:
        logger.error("OpenAI timeout ved refine-part (60s)")
        raise HTTPException(status_code=504, detail="AI-svar tog for lang tid (over 60 sekunder). Proev igen.")
    except Exception as e:
        logger.error("Fejl i refine-part: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/compile")
async def compile_scad(body: CompileScadRequest):
    """Kompilerer Python CAD-kode (build123d) til STL."""
    name = body.filename or "custom"
    result = _compile_python_cad(body.scad_code, name)
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result["log"])
    return result


# ── Intern: build123d Python CAD kompilering ──────────────────────────────────

def _compile_python_cad(cad_code: str, part_name: str) -> dict:
    """Skriver Python-fil med build123d-kode, koerer den, returnerer STL-url."""
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    task_id = uuid.uuid4().hex[:8]
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in part_name)

    py_path = TEMP_DIR / f"{safe_name}_{task_id}.py"
    stl_path = TEMP_DIR / f"{safe_name}_{task_id}.stl"

    py_path.write_text(cad_code, encoding="utf-8")

    try:
        result = subprocess.run(
            [PYTHON_BIN, str(py_path), str(stl_path)],
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        )

        log = (result.stdout.strip() + "\n" + result.stderr.strip()).strip()
        success = result.returncode == 0 and stl_path.exists()

        if success:
            stl_url = f"{SERVER_BASE}/files/{stl_path.name}"
            file_size = stl_path.stat().st_size
            logger.info(
                "build123d kompilering OK: %s (%d bytes, %.1fs)",
                safe_name, file_size, 0  # tid logges ikke her endnu
            )
            return {
                "success": True,
                "stl_url": stl_url,
                "py_url": f"{SERVER_BASE}/files/{py_path.name}",
                "log": log,
                "file_size": file_size
            }
        else:
            logger.warning("build123d fejl for %s: %s", safe_name, log[:500])
            return {
                "success": False,
                "stl_url": None,
                "py_url": f"{SERVER_BASE}/files/{py_path.name}",
                "log": log or f"Python returnerede exit code {result.returncode}"
            }

    except subprocess.TimeoutExpired:
        logger.error("build123d timeout for %s (120s)", safe_name)
        return {
            "success": False,
            "stl_url": None,
            "log": "build123d timeout (over 120 sekunder). Modellen er for kompleks."
        }
    except FileNotFoundError:
        logger.error("Python ikke fundet: %s", PYTHON_BIN)
        return {
            "success": False,
            "stl_url": None,
            "log": f"Python ikke fundet paa {PYTHON_BIN}. Tjek venv-installation."
        }
