"""
DDU 3D Wizard – FastAPI Backend
Kører på: http://localhost:8000
API-dokumentation: http://localhost:8000/docs
"""
import os
import traceback
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("ddu3d")

load_dotenv()

# Opret temp-mappe hvis den ikke eksisterer
TEMP_DIR = Path(os.getenv("TEMP_DIR", "/tmp/ddu3d"))
TEMP_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="DDU 3D Wizard API",
    description="Backend til DDU 3D Wizard – fra skitse til print",
    version="1.0.0",
)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    tb = traceback.format_exc()
    logger.error("UHANDLED EXCEPTION on %s %s\n%s", request.method, request.url.path, tb)
    return JSONResponse(status_code=500, content={"detail": str(exc), "traceback": tb})

# CORS – tillad SvelteKit dev-server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve genererede/reparerede filer statisk
app.mount("/files", StaticFiles(directory=str(TEMP_DIR)), name="files")

# Routers
from routers import generate, repair, printer, design  # noqa: E402

app.include_router(generate.router, prefix="/api/generate", tags=["Generering"])
app.include_router(repair.router,   prefix="/api/repair",   tags=["Reparation"])
app.include_router(printer.router,  prefix="/api/printer",  tags=["Printer"])
app.include_router(design.router,   prefix="/api/design",   tags=["Parametrisk Design"])


@app.get("/api/health")
def health():
    return {"status": "ok", "temp_dir": str(TEMP_DIR)}
