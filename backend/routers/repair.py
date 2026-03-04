"""
Router: /api/repair
Downloader en 3D model (GLB/OBJ) og reparerer mesh med trimesh.
Returnerer URL til den reparerede STL-fil.
"""
import os
import uuid
from pathlib import Path

import httpx
import numpy as np
import trimesh
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

TEMP_DIR = Path(os.getenv("TEMP_DIR", "/tmp/ddu3d"))
SERVER_BASE = os.getenv("SERVER_BASE", "http://localhost:8000")


class RepairRequest(BaseModel):
    model_url: str


@router.post("/mesh")
async def repair_mesh(body: RepairRequest):
    """
    1. Downloader modellen fra model_url (GLB, OBJ eller STL).
    2. Indlæser med trimesh.
    3. Udfører automatisk reparation: watertight, normaler, fjern duplikater.
    4. Gemmer som STL.
    5. Returnerer URL til den reparerede fil og en rapport.
    """
    task_id = uuid.uuid4().hex

    # ── Download model ────────────────────────────────────────────────────────
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        res = await client.get(body.model_url)

    if not res.is_success:
        raise HTTPException(
            status_code=400,
            detail=f"Kunne ikke hente model fra {body.model_url}: {res.status_code}"
        )

    # Gem original
    ext = _guess_extension(body.model_url, res.headers.get("content-type", ""))
    original_path = TEMP_DIR / f"{task_id}_original{ext}"
    original_path.write_bytes(res.content)

    # ── Indlæs og reparer med trimesh ─────────────────────────────────────────
    try:
        mesh = trimesh.load(str(original_path), force="mesh")
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"trimesh kunne ikke indlæse modellen: {e}")

    if isinstance(mesh, trimesh.scene.Scene):
        # Kombiner alle meshes i scenen til ét
        combined = trimesh.util.concatenate(
            [g for g in mesh.geometry.values() if isinstance(g, trimesh.Trimesh)]
        )
        mesh = combined

    if not isinstance(mesh, trimesh.Trimesh):
        raise HTTPException(status_code=422, detail="Modellen indeholder ingen brugbar geometri.")

    report_parts = []

    # Statistik FØR reparation
    before_watertight = mesh.is_watertight
    before_faces = len(mesh.faces)
    before_verts = len(mesh.vertices)
    report_parts.append(
        f"Før: {before_faces} flader, {before_verts} vertices, "
        f"vandtæt={before_watertight}"
    )

    # Reparer
    trimesh.repair.fix_winding(mesh)
    trimesh.repair.fix_inversion(mesh)
    trimesh.repair.fix_normals(mesh)
    mesh.process(validate=True)  # fjerner duplikater, degenererede faces og løse vertices

    # Fjern faces der indeholder NaN-vertices
    nan_mask = np.any(np.isnan(mesh.vertices), axis=1)
    if nan_mask.any():
        valid_faces_mask = ~np.any(nan_mask[mesh.faces], axis=1)
        mesh.update_faces(valid_faces_mask)
        mesh.remove_unreferenced_vertices()
        report_parts.append(f"OBS: Fjernede {int(nan_mask.sum())} NaN-vertices")

    # Gør vandtæt igen med convex hull hvis stadig ikke OK
    if not mesh.is_watertight:
        try:
            mesh = mesh.convex_hull
            report_parts.append("OBS: Brugte convex hull for at opnå vandtæt mesh")
        except Exception:
            pass

    after_faces = len(mesh.faces)
    report_parts.append(
        f"Efter: {after_faces} flader, {len(mesh.vertices)} vertices, "
        f"vandtæt={mesh.is_watertight}"
    )

    # ── Gem som STL ───────────────────────────────────────────────────────────
    repaired_path = TEMP_DIR / f"{task_id}_repaired.stl"
    mesh.export(str(repaired_path))

    repaired_url = f"{SERVER_BASE}/files/{repaired_path.name}"
    report = " · ".join(report_parts)

    return {
        "repaired_url": repaired_url,
        "report": report,
    }


def _guess_extension(url: str, content_type: str) -> str:
    url_lower = url.lower().split("?")[0]
    if url_lower.endswith(".glb"):
        return ".glb"
    if url_lower.endswith(".gltf"):
        return ".gltf"
    if url_lower.endswith(".obj"):
        return ".obj"
    if "gltf" in content_type or "glb" in content_type:
        return ".glb"
    return ".obj"
