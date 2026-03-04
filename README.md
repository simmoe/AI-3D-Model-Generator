# DDU 3D Wizard

Fra håndtegnet skitse til fysisk 3D-print — ét samlet workflow til DDU-klassen.

```
Skitse → AI 3D-model → Forfin med prompts → Reparer mesh → Slice → Print
```

## Teknologi-stak

| Lag | Teknologi |
|---|---|
| Frontend | SvelteKit + TypeScript |
| 3D viewer | Three.js (GLB/OBJ) |
| Backend | FastAPI (Python) |
| 3D generering | Replicate (TripoSR) – ~$0.01–0.05/model |
| Prompt-forfining | OpenAI GPT-4o-mini |
| Mesh-reparation | trimesh + scipy |
| Slicing | PrusaSlicer CLI |
| Printer-kommunikation | pyserial (USB) |

---

## Opsætning

### Forudsætninger

- Node.js ≥ 18.x
- Python ≥ 3.11
- [PrusaSlicer](https://www.prusa3d.com/page/prusaslicer_424/) installeret
- API-nøgler til [Replicate](https://replicate.com) og OpenAI

---

### 1. Klon og opret .env

```bash
# Kopiér miljøvariabel-eksempel
cp backend/.env.example backend/.env
# Redigér backend/.env og indsæt dine API-nøgler
```

### 2. Start backend (Python)

```bash
cd backend

# Opret virtuelt miljø (første gang)
python3 -m venv venv
source venv/bin/activate       # macOS/Linux
# .\venv\Scripts\activate      # Windows

# Installér afhængigheder
pip install -r requirements.txt

# Start server
uvicorn main:app --reload --port 8000
```

API-dokumentation: http://localhost:8000/docs

### 3. Start frontend (SvelteKit)

```bash
cd frontend

# Installér afhængigheder (første gang)
npm install

# Start dev-server
npm run dev
```

Åbn: http://localhost:5173

---

## Wizard-trin

| Trin | Beskrivelse |
|---|---|
| 1 – Skitse | Upload billede eller tegn direkte i browseren |
| 2 – Generér | Meshy.ai konverterer skitsen til en 3D mesh (30–90 sek) |
| 3 – Forfin | Brug tekst-prompts til at justere modellen; OpenAI forbedrer dine prompts |
| 4 – Reparer | `trimesh` analyserer og reparerer mesh-fejl automatisk |
| 5 – Print | PrusaSlicer slicer til G-code; send direkte til printer via USB |

---

## Mapper

```
DDU 3D/
├── frontend/          # SvelteKit UI
│   └── src/
│       ├── lib/
│       │   ├── api.ts               # API-klient
│       │   ├── stores/wizard.ts     # Global state
│       │   └── components/
│       │       ├── DrawingCanvas.svelte
│       │       ├── ModelViewer.svelte
│       │       ├── StepIndicator.svelte
│       │       └── steps/           # Step1–5
│       └── routes/
│           └── +page.svelte         # Hoved-wizard
└── backend/           # FastAPI
    ├── main.py
    └── routers/
        ├── generate.py   # Meshy.ai + OpenAI
        ├── repair.py     # trimesh mesh-reparation
        └── printer.py    # PrusaSlicer + pyserial
```

---

## Pædagogisk note

AI-modeller er et godt udgangspunkt, men sjældent 100% klar til print. Trin 4 (reparation) giver eleverne en konkret oplevelse af forskellen på:

- **AI-genereret polygon-net** — overbevisende form, upræcis geometri
- **Teknisk CAD-model** — matematisk korrekt, præcise tolerancer, altid vandtæt

Dette er kerneforståelse i DDU's designproces.
